import re
import unicodedata
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from html import unescape
from typing import Any, Literal

import yaml
from parsimonious.exceptions import ParseError
from parsimonious.grammar import Grammar
from parsimonious.nodes import Node

from kaboa.amounts import (
    Amount,
    AmountError,
    Quantity,
    find_node,
    find_nodes,
    parse_amount,
)
from kaboa.errors import KaboaSyntaxError, KaboaWarning

_FRONTMATTER_CLOSE = re.compile(r"^---[ \t]*\r?$", re.MULTILINE)
HTML_COMMENT = re.compile(r"(?<!\\)<!--.*?-->", re.DOTALL)
_STEP_SEPARATOR = re.compile(r"\n\s*\n")
# Candidate starts only; not after a word character (e-mail addresses, `&#39;`) or a backslash (escape).
_START = re.compile(r"(?<![\w&\\])[@#](?=[^\W\d]|\{)")
_HIDDEN = re.compile(r"^\s*(\$!)", re.MULTILINE)
_BANG = re.compile(r"(?<!\\)\$!")
# Not `-->` (HTML comments) and not escaped.
_ARROW = re.compile(r"(?<![-\\])->")
_ATX_HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]|$)")
_SETEXT_UNDERLINE = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
# A block that is just `<h1>...</h1>` (any level) is a heading too.
HTML_HEADING = re.compile(
    r"<h([1-6])(?:\s[^>]*)?>(.*?)</h\1\s*>", re.IGNORECASE | re.DOTALL
)

# Matched from the character after the sigil; the match may be a prefix of the text.
_GRAMMAR = Grammar(
    r"""
    ingredient      = simple / braced
    cookware        = simple / cookware_braced
    simple          = ~r"[^\W\d]\w*"
    braced          = "{" ws name ws (override ws)* (operator amount)? "}"
    operator        = "=-" / "="
    cookware_braced = "{" ws name ws (override ws)* "}"
    override        = override_op ws override_text
    override_op     = "|-" / "|"
    override_text   = text_wrapped / text_plain
    text_wrapped    = group &(ws ("=" / "|" / "}"))
    text_plain      = (escape / group / ~r"[^{}\\=|]+")+
    name            = name_wrapped / name_plain
    name_wrapped    = group &(ws ("=" / "|" / "}"))
    name_plain      = (escape / group / ~r"[^{}\\=|]+")+
    amount          = (escape / group / ~r"[^{}\\]+")*
    group           = "{" (escape / group / ~r"[^{}\\]+")* "}"
    escape          = ~r"\\."
    ws              = ~r"\s*"
    """
)


Span = tuple[int, int]


@dataclass(frozen=True)
class IngredientUsage:
    name: str
    # Offsets into `Step.text`, sigil included.
    used_at: Span
    amount: Amount | None = None
    # Declared as an intermediate result by `->`.
    produced: bool = False
    # What `| text` shows in the text, and `|- text` in the list.
    text: str | None = None
    list_text: str | None = None
    # Offsets into `Step.text` of the whole `|- text`.
    list_at: Span | None = None


@dataclass(frozen=True)
class CookwareUsage:
    name: str
    used_at: Span
    text: str | None = None
    list_text: str | None = None
    list_at: Span | None = None


@dataclass(frozen=True)
class Heading:
    level: int
    text: str


@dataclass
class Step:
    text: str
    # Offset of `text` in the source.
    start: int
    ingredients: list[IngredientUsage] = field(default_factory=list)
    cookware: list[CookwareUsage] = field(default_factory=list)
    # Spans into `text` from a `$!` to the end of its line; not to be rendered.
    hidden: list[Span] = field(default_factory=list)
    # The span of the `->` that declares intermediate results.
    arrow: Span | None = None
    # Only `step` blocks are cooking steps; the others are structure.
    kind: Literal["step", "heading", "declaration"] = "step"
    heading: Heading | None = None

    def is_hidden(self, span: Span) -> bool:
        return any(start <= span[0] and span[1] <= end for start, end in self.hidden)


@dataclass(frozen=True)
class StepUsage[T]:
    # Index into `Recipe.steps`.
    step: int
    usage: T


@dataclass
class Ingredient:
    # As written at the declaration.
    name: str
    # In source order.
    usages: list[StepUsage[IngredientUsage]]

    @property
    def declared_at(self) -> StepUsage[IngredientUsage]:
        """The first usage is the declaration."""
        return self.usages[0]

    @property
    def is_intermediate(self) -> bool:
        """Declared by a `->`, so it is made along the way and not bought."""
        return self.declared_at.usage.produced

    @property
    def text(self) -> str | None:
        """The `|` text of the declaration, which later usages show as well."""
        return self.declared_at.usage.text

    @property
    def list_name(self) -> str:
        """What the ingredient list shows: `|-`, else `|`, else the name."""
        usage = self.declared_at.usage
        for shown in (usage.list_text, usage.text):
            if shown is not None:
                return shown
        return usage.name


@dataclass
class Cookware:
    # As written at the declaration.
    name: str
    # In source order.
    usages: list[StepUsage[CookwareUsage]]

    @property
    def declared_at(self) -> StepUsage[CookwareUsage]:
        """The first usage is the declaration."""
        return self.usages[0]

    @property
    def text(self) -> str | None:
        """The `|` text of the declaration, which later usages show as well."""
        return self.declared_at.usage.text

    @property
    def list_name(self) -> str:
        """What the cookware list shows: `|-`, else `|`, else the name."""
        usage = self.declared_at.usage
        for shown in (usage.list_text, usage.text):
            if shown is not None:
                return shown
        return usage.name


@dataclass
class Recipe:
    metadata: dict[str, Any]
    steps: list[Step]
    # Both keyed by `name_key(name)`, in order of declaration.
    ingredients: dict[str, Ingredient] = field(default_factory=dict)
    cookware: dict[str, Cookware] = field(default_factory=dict)
    warnings: list[KaboaWarning] = field(default_factory=list)
    # The first level 1 heading, else the front matter `title`.
    title: str | None = None


def name_key(name: str) -> str:
    return " ".join(name.split()).casefold()


_YAML_KINDS = {
    list: "a list",
    str: "a string",
    bool: "a boolean",
    int: "a number",
    float: "a number",
}


def split_frontmatter(
    source: str, path: str | None = None
) -> tuple[dict[str, Any], int]:
    """Return the metadata and the offset in `source` where the body starts."""
    if not source.startswith("---"):
        return {}, 0

    def error(message, span, label, help=None):
        return KaboaSyntaxError(message, source, span, label, path=path, help=help)

    first_line_end = source.find("\n")
    if first_line_end == -1:
        first_line_end = len(source)
    if source[3:first_line_end].strip():
        raise error(
            "invalid front matter delimiter",
            (0, first_line_end),
            "the opening delimiter must be a line containing only `---`",
        )

    yaml_start = first_line_end + 1
    closing = _FRONTMATTER_CLOSE.search(source, yaml_start)
    if closing is None:
        raise error(
            "unclosed front matter",
            (0, 3),
            "front matter starts here but is never closed",
            "close it with a line containing only `---`",
        )

    yaml_text = source[yaml_start : closing.start()]
    try:
        data = yaml.safe_load(yaml_text)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        at = yaml_start + mark.index if mark else 0
        # Errors at the end of the stream would otherwise point at the closing `---`.
        at = min(at, len(source[: closing.start()].rstrip()) - 1)
        problem = getattr(exc, "problem", None) or str(exc)
        label = problem.splitlines()[0] if problem else "invalid YAML"
        raise error("invalid YAML in front matter", (at, at + 1), label) from None

    if data is None:
        data = {}
    elif not isinstance(data, dict):
        content_start = yaml_start + len(yaml_text) - len(yaml_text.lstrip())
        kind = _YAML_KINDS.get(type(data), "a value")
        raise error(
            "front matter must be a mapping",
            (content_start, yaml_start + len(yaml_text.rstrip())),
            f"expected keys with values, found {kind}",
        )
    return data, min(closing.end() + 1, len(source))


def _split_steps(source: str, body_start: int) -> Iterator[tuple[int, str]]:
    # Mask even the newlines inside comments before looking for blank lines.
    # Matching the original length keeps every span relative to the source.
    body = HTML_COMMENT.sub(lambda m: " " * len(m[0]), source[body_start:])
    cursor = 0
    for separator in [*_STEP_SEPARATOR.finditer(body), None]:
        end = separator.start() if separator else len(body)
        chunk = body[cursor:end]
        if stripped := chunk.strip():
            lead = cursor + len(chunk) - len(chunk.lstrip())
            yield body_start + lead, stripped
        if separator:
            cursor = separator.end()


def _scan_braces(text: str, open_at: int) -> tuple[int | None, list[tuple[int, str]]]:
    """Return the index of the matching `}` and the top-level `|` and first `=`."""
    depth = 0
    delimiters: list[tuple[int, str]] = []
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
                return i, delimiters
        elif char in "=|" and depth == 1:  # noqa: SIM102
            # What follows the first `=` is the amount, where `|` is just text.
            if not any(kind == "=" for _, kind in delimiters):
                delimiters.append((i, char))
        i += 1
    return None, delimiters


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

    close, delimiters = _scan_braces(text, at)
    if close is None:
        return error(
            "unclosed brace",
            (at, at + 1),
            "this brace is never closed",
            f"close it with `}}`, or write `\\{sigil}` for a literal `{sigil}`",
        )
    equals = next((i for i, kind in delimiters if kind == "="), None)
    first = delimiters[0][0] if delimiters else close
    if not text[at + 1 : first].strip():
        if not delimiters:
            return error("missing name", (at - 1, close + 1), "expected a name")
        return error(
            "missing name",
            (first, first + 1),
            f"expected a name before `{text[first]}`",
        )
    for index, (pos, kind) in enumerate(delimiters):
        if kind != "|":
            continue
        start = pos + 1 + (text[pos + 1 : pos + 2] == "-")
        end = delimiters[index + 1][0] if index + 1 < len(delimiters) else close
        if not text[start:end].strip():
            return error(
                f"missing text after `{text[pos:start]}`",
                (pos, start),
                "expected the text to show",
            )
    if not is_ingredient and equals is not None:
        amount_end = equals + len(text[equals:close].rstrip())
        return error(
            "cookware cannot have an amount",
            (equals, amount_end),
            "remove this amount",
            "only ingredients can have amounts",
        )
    return error("invalid syntax", (at - 1, close + 1), "could not parse this element")


def _group_text(node: Node) -> str:
    """The text of a `name` or `override_text` node, without wrapping braces."""
    child = node.children[0]
    if child.expr_name in ("name_wrapped", "text_wrapped"):
        text = child.children[0].text[1:-1]
    else:
        text = child.text
    return re.sub(r"\\([{}|=])", r"\1", text.strip())


@dataclass(frozen=True)
class _Element:
    is_ingredient: bool
    name: str
    used_at: Span
    amount: Amount | None = None
    text: str | None = None
    list_text: str | None = None
    list_at: Span | None = None


def _match_element(
    source: str, offset: int, text: str, match: re.Match[str], path: str | None
) -> _Element:
    """Parse the element at the sigil `match`."""
    is_ingredient = text[match.start()] == "@"
    rule = _GRAMMAR["ingredient" if is_ingredient else "cookware"]
    try:
        node = rule.match(text, match.end())
    except ParseError:
        raise _diagnose(
            source, offset, text, match.end(), is_ingredient, path
        ) from None
    if simple := find_node(node, "simple"):
        name = simple.text
    else:
        name_node = find_node(node, "name")
        assert name_node is not None
        name = _group_text(name_node)
    used_at = (match.start(), node.end)
    if not name:
        raise KaboaSyntaxError(
            "missing name",
            source,
            (offset + used_at[0], offset + used_at[1]),
            "the name is empty",
            path=path,
        )
    if text[node.end : node.end + 1] == "}":
        raise KaboaSyntaxError(
            "unmatched closing brace",
            source,
            (offset + node.end, offset + node.end + 1),
            "this brace has no matching `{`",
            path=path,
            help="write `\\}` for a literal `}`",
        )
    text_override = list_override = None
    list_at = None
    for override in find_nodes(node, "override"):
        operator_node = find_node(override, "override_op")
        value_node = find_node(override, "override_text")
        assert operator_node is not None and value_node is not None
        shown = operator_node.text
        span = (override.start, override.start + len(override.text.rstrip()))

        def problem(message: str, label: str, span: Span = span) -> KaboaSyntaxError:
            return KaboaSyntaxError(
                message,
                source,
                (offset + span[0], offset + span[1]),
                label,
                path=path,
            )

        value = _group_text(value_node)
        if not value:
            raise problem(
                f"missing text after `{shown}`",
                "expected the text to show",
                (operator_node.start, operator_node.end),
            )
        if shown == "|-":
            if list_override is not None:
                raise problem("`|-` is given twice", "an element can have one `|-`")
            list_override, list_at = value, span
        else:
            if text_override is not None:
                raise problem("`|` is given twice", "an element can have one `|`")
            text_override = value
    amount = None
    if (operator := find_node(node, "operator")) is not None:
        amount_node = find_node(node, "amount")
        assert amount_node is not None
        is_part = operator.text == "=-"
        if not amount_node.text.strip() and not is_part:
            raise KaboaSyntaxError(
                "missing amount",
                source,
                (offset + operator.start, offset + operator.end),
                "expected an amount after `=`",
                path=path,
                help="remove the `=` if the ingredient has no amount",
            )
        try:
            amount = parse_amount(
                amount_node.text, is_part=is_part, offset=amount_node.start
            )
        except AmountError as error:
            base = offset + amount_node.start
            raise KaboaSyntaxError(
                error.message,
                source,
                (base + error.span[0], base + error.span[1]),
                error.label,
                path=path,
                help=error.help,
            ) from None
    return _Element(
        is_ingredient,
        name,
        used_at,
        amount,
        text_override,
        list_override,
        list_at,
    )


def _check_declaration(
    source: str, offset: int, text: str, line_end: int, hidden_at: int, path: str | None
) -> None:
    """Ensure only elements and whitespace follow the `$!` at `hidden_at`."""
    # Cutting at the line end keeps elements from reaching into the next line.
    line = text[:line_end]
    pos = hidden_at + 2
    while True:
        match = _START.search(line, pos)
        gap = line[pos : match.start() if match else len(line)]
        if gap.strip():
            gap_start = offset + pos + len(gap) - len(gap.lstrip())
            raise KaboaSyntaxError(
                "unexpected text in declaration",
                source,
                (gap_start, gap_start + len(gap.strip())),
                "only ingredients and cookware may follow `$!`",
                path=path,
                help="the rest of the line is not rendered; move this text to another line",
            )
        if match is None:
            return
        element = _match_element(source, offset, line, match, path)
        pos = element.used_at[1]


def _parse_step(source: str, start: int, text: str, path: str | None) -> Step:
    step = Step(source[start : start + len(text)], start)
    for hidden in _HIDDEN.finditer(text):
        line_end = text.find("\n", hidden.end())
        line_end = len(text) if line_end == -1 else line_end
        _check_declaration(source, start, text, line_end, hidden.start(1), path)
        step.hidden.append((hidden.start(1), line_end))
    line_starts = {hidden_start for hidden_start, _ in step.hidden}
    for bang in _BANG.finditer(text):
        if bang.start() not in line_starts:
            raise KaboaSyntaxError(
                "misplaced declaration marker",
                source,
                (start + bang.start(), start + bang.end()),
                "`$!` is only allowed at the start of a line",
                path=path,
                help="write `\\$!` for a literal `$!`",
            )
    pos = 0
    while (match := _START.search(text, pos)) is not None:
        element = _match_element(source, start, text, match, path)
        if element.is_ingredient:
            step.ingredients.append(
                IngredientUsage(
                    element.name,
                    element.used_at,
                    element.amount,
                    text=element.text,
                    list_text=element.list_text,
                    list_at=element.list_at,
                )
            )
        else:
            step.cookware.append(
                CookwareUsage(
                    element.name,
                    element.used_at,
                    text=element.text,
                    list_text=element.list_text,
                    list_at=element.list_at,
                )
            )
        pos = element.used_at[1]
    _apply_arrow(source, text, step, path)
    _classify(step)
    return step


def _apply_arrow(source: str, text: str, step: Step, path: str | None) -> None:
    """Find the `->` of a step and mark the ingredients after it as produced."""
    masked = list(text)
    elements = [u.used_at for u in step.ingredients] + [
        u.used_at for u in step.cookware
    ]
    for begin, end in [*step.hidden, *elements]:
        masked[begin:end] = " " * (end - begin)
    masked_text = "".join(masked)
    arrow = _ARROW.search(masked_text)
    if arrow is None:
        return

    def error(message: str, span: Span, label: str) -> KaboaSyntaxError:
        return KaboaSyntaxError(
            message,
            source,
            (step.start + span[0], step.start + span[1]),
            label,
            path=path,
            help="write `\\->` for a literal arrow",
        )

    after = arrow.end()
    if stray := re.search(r"\S+", masked_text[after:]):
        span = (after + stray.start(), after + stray.end())
        raise error(
            "unexpected text after `->`", span, "only ingredients may follow `->`"
        )
    for cookware in step.cookware:
        if cookware.used_at[0] >= after and not step.is_hidden(cookware.used_at):
            raise error(
                "unexpected cookware after `->`",
                cookware.used_at,
                "only ingredients may follow `->`",
            )
    results = [
        index
        for index, usage in enumerate(step.ingredients)
        if usage.used_at[0] >= after and not step.is_hidden(usage.used_at)
    ]
    if not results:
        raise error(
            "missing result after `->`",
            arrow.span(),
            "expected an ingredient after this arrow",
        )
    for index in results:
        step.ingredients[index] = replace(step.ingredients[index], produced=True)
    step.arrow = arrow.span()


def _classify(step: Step) -> None:
    visible = []
    pos = 0
    for start, end in step.hidden:
        visible.append(step.text[pos:start])
        pos = end
    visible.append(step.text[pos:])
    text = HTML_COMMENT.sub("", "".join(visible))
    lines = [line for line in text.split("\n") if line.strip()]
    if not lines:
        step.kind = "declaration"
    elif len(lines) == 1 and (atx := _ATX_HEADING.match(lines[0])):
        rest = lines[0][atx.end(1) :].strip()
        text = re.sub(r"(?:^|[ \t]+)#+$", "", rest).strip()
        step.kind, step.heading = "heading", Heading(len(atx.group(1)), text)
    elif len(lines) == 2 and (setext := _SETEXT_UNDERLINE.match(lines[1])):
        level = 1 if setext.group(1).startswith("=") else 2
        step.kind, step.heading = "heading", Heading(level, lines[0].strip())
    elif html := HTML_HEADING.fullmatch("\n".join(lines).strip()):
        plain = unescape(re.sub(r"<[^>]*>", "", html.group(2)))
        step.kind = "heading"
        step.heading = Heading(int(html.group(1)), " ".join(plain.split()))


def _unused_declarations(
    source: str,
    path: str | None,
    steps: list[Step],
    ingredients: dict[str, Ingredient],
    cookware: dict[str, Cookware],
) -> list[KaboaWarning]:
    def warn(kind: str, name: str, step: int, used_at: Span) -> KaboaWarning:
        start = steps[step].start
        return KaboaWarning(
            f"{kind} `{name}` is declared in a hidden block but never used outside of it",
            source,
            (start + used_at[0], start + used_at[1]),
            "only used in hidden declarations",
            path=path,
            help="use it in a visible step, or remove the declaration",
        )

    warnings = []
    for ingredient in ingredients.values():
        if all(steps[u.step].is_hidden(u.usage.used_at) for u in ingredient.usages):
            declared = ingredient.declared_at
            warnings.append(
                warn(
                    "ingredient", ingredient.name, declared.step, declared.usage.used_at
                )
            )
    for item in cookware.values():
        if all(steps[u.step].is_hidden(u.usage.used_at) for u in item.usages):
            declared = item.declared_at
            warnings.append(
                warn("cookware", item.name, declared.step, declared.usage.used_at)
            )
    return warnings


def _unused_results(
    source: str,
    path: str | None,
    steps: list[Step],
    ingredients: dict[str, Ingredient],
) -> list[KaboaWarning]:
    warnings = []
    for ingredient in ingredients.values():
        produced = [u for u in ingredient.usages if u.usage.produced]
        used = any(
            not u.usage.produced and not steps[u.step].is_hidden(u.usage.used_at)
            for u in ingredient.usages
        )
        if not produced or used:
            continue
        first = produced[0]
        start = steps[first.step].start
        used_at = first.usage.used_at
        warnings.append(
            KaboaWarning(
                f"intermediate result `{ingredient.name}` is never used",
                source,
                (start + used_at[0], start + used_at[1]),
                "produced here but not used in any step",
                path=path,
                help="use it in a step, or remove it after the `->`",
            )
        )
    return warnings


def _unit_key(unit: str) -> str:
    return "".join(
        char
        for char in unit
        if not char.isspace() and not unicodedata.category(char).startswith("P")
    )


def _similar_units(
    source: str, path: str | None, steps: list[Step]
) -> list[KaboaWarning]:
    """Warn about spellings of a unit that differ only in whitespace or punctuation."""
    spellings: dict[str, list[tuple[str, Span]]] = {}
    for step in steps:
        for usage in step.ingredients:
            quantity = usage.amount.value if usage.amount else None
            if not isinstance(quantity, Quantity) or quantity.unit is None:
                continue
            assert quantity.unit_at is not None
            # Units made only of punctuation, like `%`, have nothing left to compare.
            if key := _unit_key(quantity.unit):
                span = (
                    step.start + quantity.unit_at[0],
                    step.start + quantity.unit_at[1],
                )
                spellings.setdefault(key, []).append((quantity.unit, span))

    warnings = []
    for uses in spellings.values():
        counts = Counter(unit for unit, _ in uses)
        # Ties go to the spelling used first, since `max` returns the first maximum.
        usual, usual_span = max(uses, key=lambda use: counts[use[0]])
        line = source.count("\n", 0, usual_span[0]) + 1
        for unit, span in uses:
            if unit != usual:
                warnings.append(
                    KaboaWarning(
                        f"unit `{unit}` is very similar to `{usual}`",
                        source,
                        span,
                        "possibly a typo",
                        path=path,
                        help=f"`{usual}` is written at line {line}; use one spelling",
                    )
                )
    return warnings


def _line_of(source: str, offset: int) -> int:
    return source.count("\n", 0, offset) + 1


def _check_list_overrides(
    source: str,
    path: str | None,
    steps: list[Step],
    ingredients: dict[str, Ingredient],
    cookware: dict[str, Cookware],
) -> None:
    """`|-` belongs to the declaration, the first usage; anywhere else it is an error."""
    errors = []
    groups: list[tuple[str, dict[str, Ingredient] | dict[str, Cookware]]] = [
        ("ingredient", ingredients),
        ("cookware", cookware),
    ]
    for kind, items in groups:
        for item in items.values():
            declared = item.declared_at
            line = _line_of(
                source, steps[declared.step].start + declared.usage.used_at[0]
            )
            for later in item.usages[1:]:
                if later.usage.list_at is None:
                    continue
                start = steps[later.step].start
                begin, end = later.usage.list_at
                errors.append(
                    KaboaSyntaxError(
                        f"`|-` can only be used where {kind} `{item.name}` is declared",
                        source,
                        (start + begin, start + end),
                        f"`{item.name}` was already declared at line {line}",
                        path=path,
                        help="move the `|-` to the declaration, or remove it",
                    )
                )
    if errors:
        raise min(errors, key=lambda error: error.span)


def _redundant_hidden_usages(
    source: str,
    path: str | None,
    steps: list[Step],
    ingredients: dict[str, Ingredient],
    cookware: dict[str, Cookware],
) -> list[KaboaWarning]:
    """A hidden usage after the declaration does nothing, unless it carries an amount."""
    warnings = []
    groups: list[tuple[str, dict[str, Ingredient] | dict[str, Cookware]]] = [
        ("ingredient", ingredients),
        ("cookware", cookware),
    ]
    for kind, items in groups:
        for item in items.values():
            declared = item.declared_at
            line = _line_of(
                source, steps[declared.step].start + declared.usage.used_at[0]
            )
            for later in item.usages[1:]:
                usage = later.usage
                step = steps[later.step]
                if not step.is_hidden(usage.used_at):
                    continue
                if getattr(usage, "amount", None) is not None:
                    continue
                warnings.append(
                    KaboaWarning(
                        f"{kind} `{item.name}` is used in a hidden block but was already declared",
                        source,
                        (step.start + usage.used_at[0], step.start + usage.used_at[1]),
                        f"already declared at line {line}",
                        path=path,
                        help="remove it, or use it in a step",
                    )
                )
    return warnings


def parse(source: str, path: str | None = None) -> Recipe:
    """Parse a recipe; raises `KaboaSyntaxError` on malformed elements."""
    metadata, body_start = split_frontmatter(source, path)
    steps = [
        _parse_step(source, start, text, path)
        for start, text in _split_steps(source, body_start)
    ]
    ingredients: dict[str, Ingredient] = {}
    cookware: dict[str, Cookware] = {}
    for index, step in enumerate(steps):
        for ingredient_usage in step.ingredients:
            ingredient = ingredients.setdefault(
                name_key(ingredient_usage.name), Ingredient(ingredient_usage.name, [])
            )
            ingredient.usages.append(StepUsage(index, ingredient_usage))
        for cookware_usage in step.cookware:
            item = cookware.setdefault(
                name_key(cookware_usage.name), Cookware(cookware_usage.name, [])
            )
            item.usages.append(StepUsage(index, cookware_usage))
    _check_list_overrides(source, path, steps, ingredients, cookware)
    warnings = (
        _unused_declarations(source, path, steps, ingredients, cookware)
        + _redundant_hidden_usages(source, path, steps, ingredients, cookware)
        + _unused_results(source, path, steps, ingredients)
        + _similar_units(source, path, steps)
    )

    headings = [(s, s.heading) for s in steps if s.heading and s.heading.level == 1]
    for extra, _ in headings[1:]:
        first_line = extra.text.split("\n", 1)[0]
        warnings.append(
            KaboaWarning(
                "there is more than one level 1 heading",
                source,
                (extra.start, extra.start + len(first_line)),
                "only the first level 1 heading is the recipe title",
                path=path,
                help="use a level 2 heading for sections",
            )
        )
    declared_title = metadata.get("title")
    title = (headings[0][1].text if headings else "") or (
        str(declared_title) if declared_title is not None else None
    )
    return Recipe(
        metadata,
        steps,
        ingredients,
        cookware,
        sorted(warnings, key=lambda warning: warning.span),
        title or None,
    )
