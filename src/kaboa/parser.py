import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import yaml
from parsimonious.exceptions import ParseError
from parsimonious.grammar import Grammar
from parsimonious.nodes import Node

from kaboa.errors import KaboaSyntaxError

_FRONTMATTER = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", re.DOTALL)
_STEP_SEPARATOR = re.compile(r"\n\s*\n")
# Candidate starts only; not after a word character (e-mail addresses, `&#39;`) or a backslash (escape).
_START = re.compile(r"(?<![\w&\\])[@#](?=[^\W\d]|\{)")

# Matched from the character after the sigil; the match may be a prefix of the text.
_GRAMMAR = Grammar(
    r"""
    ingredient      = simple / braced
    cookware        = simple / cookware_braced
    simple          = ~r"[^\W\d]\w*"
    braced          = "{" ws name ws ("=" amount)? "}"
    cookware_braced = "{" ws name ws "}"
    name            = name_wrapped / name_plain
    name_wrapped    = group &(ws ("=" / "}"))
    name_plain      = (escape / group / ~r"[^{}\\=]+")+
    amount          = (escape / group / ~r"[^{}\\]+")*
    group           = "{" (escape / group / ~r"[^{}\\]+")* "}"
    escape          = ~r"\\."
    ws              = ~r"\s*"
    """
)


@dataclass(frozen=True)
class Ingredient:
    name: str
    # (start, end) offsets into `Step.text`, sigil included.
    used_at: tuple[int, int]


@dataclass(frozen=True)
class Cookware:
    name: str
    used_at: tuple[int, int]


@dataclass
class Step:
    text: str
    ingredients: list[Ingredient] = field(default_factory=list)
    cookware: list[Cookware] = field(default_factory=list)


@dataclass
class Recipe:
    metadata: dict[str, Any]
    steps: list[Step]


def split_frontmatter(source: str) -> tuple[dict[str, Any], int]:
    """Return the metadata and the offset in `source` where the body starts."""
    match = _FRONTMATTER.match(source)
    if match is None:
        return {}, 0
    metadata = yaml.safe_load(match.group(1)) or {}
    return metadata, match.end()


def _split_steps(source: str, body_start: int) -> Iterator[tuple[int, int]]:
    cursor = body_start
    for separator in [*_STEP_SEPARATOR.finditer(source, body_start), None]:
        end = separator.start() if separator else len(source)
        chunk = source[cursor:end]
        if stripped := chunk.strip():
            lead = cursor + len(chunk) - len(chunk.lstrip())
            yield lead, lead + len(stripped)
        if separator:
            cursor = separator.end()


def _scan_braces(text: str, open_at: int) -> tuple[int | None, int | None]:
    """Return the index of the matching `}` and of the first top-level `=`."""
    depth = 0
    equals = None
    i = open_at
    while i < len(text):
        char = text[i]
        if char == "\\":
            i += 2
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return i, equals
        elif char == "=" and depth == 1 and equals is None:
            equals = i
        i += 1
    return None, equals


def _diagnose(
    source: str,
    offset: int,
    text: str,
    at: int,
    is_ingredient: bool,
    path: str | None,
) -> KaboaSyntaxError:
    """Explain why the element whose body starts at `at` in `text` does not parse."""
    sigil = text[at - 1]

    def error(message, span, label, help=None):
        absolute = (offset + span[0], offset + span[1])
        return KaboaSyntaxError(message, source, absolute, label, path=path, help=help)

    close, equals = _scan_braces(text, at)
    if close is None:
        return error(
            "unclosed brace",
            (at, at + 1),
            "this brace is never closed",
            f"close it with `}}`, or write `\\{sigil}` for a literal `{sigil}`",
        )
    name_end = close if equals is None else equals
    if not text[at + 1 : name_end].strip():
        if equals is None:
            return error("missing name", (at - 1, close + 1), "expected a name")
        return error("missing name", (equals, equals + 1), "expected a name before `=`")
    if not is_ingredient and equals is not None:
        amount_end = equals + len(text[equals:close].rstrip())
        return error(
            "cookware cannot have an amount",
            (equals, amount_end),
            "remove this amount",
            "only ingredients can have amounts",
        )
    return error("invalid syntax", (at - 1, close + 1), "could not parse this element")


def _extract_name(node: Node) -> str | None:
    match node.expr_name:
        case "simple":
            return node.text.replace("_", " ")
        case "name_wrapped":
            name = node.children[0].text[1:-1]
        case "name_plain":
            name = node.text
        case _:
            for child in node.children:
                if (name := _extract_name(child)) is not None:
                    return name
            return None
    return re.sub(r"\\([{}])", r"\1", name.strip())


def _parse_step(source: str, start: int, end: int, path: str | None) -> Step:
    text = source[start:end]
    step = Step(text)
    pos = 0
    # Amounts are matched by the grammar but not stored yet.
    while (match := _START.search(text, pos)) is not None:
        is_ingredient = text[match.start()] == "@"
        rule = _GRAMMAR["ingredient" if is_ingredient else "cookware"]
        try:
            node = rule.match(text, match.end())
        except ParseError:
            raise _diagnose(
                source, start, text, match.end(), is_ingredient, path
            ) from None
        name = _extract_name(node)
        assert name is not None
        used_at = (match.start(), node.end)
        if not name:
            raise KaboaSyntaxError(
                "missing name",
                source,
                (start + used_at[0], start + used_at[1]),
                "the name is empty",
                path=path,
            )
        if text[node.end : node.end + 1] == "}":
            raise KaboaSyntaxError(
                "unmatched closing brace",
                source,
                (start + node.end, start + node.end + 1),
                "this brace has no matching `{`",
                path=path,
                help="write `\\}` for a literal `}`",
            )
        if is_ingredient:
            step.ingredients.append(Ingredient(name, used_at))
        else:
            step.cookware.append(Cookware(name, used_at))
        pos = node.end
    return step


def parse(source: str, path: str | None = None) -> Recipe:
    """Parse a recipe; raises `KaboaSyntaxError` on malformed elements."""
    metadata, body_start = split_frontmatter(source)
    steps = [
        _parse_step(source, start, end, path)
        for start, end in _split_steps(source, body_start)
    ]
    return Recipe(metadata, steps)
