import re
from dataclasses import dataclass, field
from typing import Any

import yaml
from parsimonious.exceptions import ParseError
from parsimonious.grammar import Grammar
from parsimonious.nodes import Node

_FRONTMATTER = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", re.DOTALL)
_STEP_SEPARATOR = re.compile(r"\n\s*\n")
# Candidate starts only; not after a word character, so e-mail addresses and `&#39;` are ignored.
_START = re.compile(r"(?<![\w&])[@#](?=[^\W\d]|\{)")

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


def split_frontmatter(source: str) -> tuple[dict[str, Any], str]:
    match = _FRONTMATTER.match(source)
    if match is None:
        return {}, source
    metadata = yaml.safe_load(match.group(1)) or {}
    return metadata, source[match.end() :]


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


def parse_step(text: str) -> Step:
    step = Step(text)
    pos = 0
    # Amounts are matched by the grammar but not stored yet.
    while (start := _START.search(text, pos)) is not None:
        is_ingredient = text[start.start()] == "@"
        rule = _GRAMMAR["ingredient" if is_ingredient else "cookware"]
        try:
            node = rule.match(text, start.end())
        except ParseError:
            pos = start.end()
            continue
        name = _extract_name(node)
        assert name is not None
        used_at = (start.start(), node.end)
        if is_ingredient:
            step.ingredients.append(Ingredient(name, used_at))
        else:
            step.cookware.append(Cookware(name, used_at))
        pos = node.end
    return step


def parse(source: str) -> Recipe:
    metadata, body = split_frontmatter(source)
    chunks = _STEP_SEPARATOR.split(body.strip())
    return Recipe(metadata, [parse_step(chunk) for chunk in chunks if chunk])
