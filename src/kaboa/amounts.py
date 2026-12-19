import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction

from parsimonious.exceptions import ParseError
from parsimonious.grammar import Grammar
from parsimonious.nodes import Node

_GRAMMAR = Grammar(
    r"""
    amount   = approx? (text / quantity)
    approx   = "~" ws
    text     = &"{" group
    quantity = low ("-" high)? (":" unit)?
    low      = ~r"\d+/\d+|\d+\.\d+|\.\d+|\d+"
    high     = ~r"\d+/\d+|\d+\.\d+|\.\d+|\d+"
    unit     = group / ~r"[^\s{}\\:]+"
    group    = "{" (escape / group / ~r"[^{}\\]+")* "}"
    escape   = ~r"\\."
    ws       = ~r"\s*"
    """
)


@dataclass(frozen=True)
class Text:
    """Free text such as `{to taste}`."""

    text: str


Number = Decimal | Fraction


@dataclass(frozen=True)
class Range:
    low: Number
    high: Number


@dataclass(frozen=True)
class Quantity:
    """A number or a range, with an optional unit."""

    value: Number | Range
    unit: str | None = None
    # Offsets into `Step.text`, braces included.
    unit_at: tuple[int, int] | None = field(default=None, compare=False)


@dataclass(frozen=True)
class Amount:
    # `None` means "the rest"; only valid for parts.
    value: Quantity | Text | None
    # `=-` takes a part of the total; `=` adds to it.
    is_part: bool
    # Written with a leading `~` ("ca.").
    approximate: bool = False


class AmountError(Exception):
    """An invalid amount; `span` is relative to the text given to `parse_amount`."""

    def __init__(
        self, message: str, span: tuple[int, int], label: str, help: str | None = None
    ) -> None:
        super().__init__(message)
        self.message = message
        self.span = span
        self.label = label
        self.help = help


def find_nodes(node: Node, expr_name: str) -> Iterator[Node]:
    """Yield the outermost nodes named `expr_name`, in order."""
    if node.expr_name == expr_name:
        yield node
        return
    for child in node.children:
        yield from find_nodes(child, expr_name)


def find_node(node: Node, expr_name: str) -> Node | None:
    """Return the first node named `expr_name` in a depth-first search."""
    if node.expr_name == expr_name:
        return node
    for child in node.children:
        if (found := find_node(child, expr_name)) is not None:
            return found
    return None


def _unwrap(group: str) -> str:
    return re.sub(r"\\([{}])", r"\1", group[1:-1].strip())


def _number(node: Node, lead: int) -> Number:
    if "/" not in node.text:
        return Decimal(node.text)
    try:
        return Fraction(node.text)
    except ZeroDivisionError:
        raise AmountError(
            "division by zero",
            (lead + node.start, lead + node.end),
            "the denominator must not be zero",
        ) from None


def _invalid(text: str, pos: int, lead: int) -> AmountError:
    if pos >= len(text):
        span, label = (len(text) - 1, len(text)), "the amount is incomplete"
    else:
        span, label = (pos, pos + 1), f"unexpected `{text[pos]}`"
    help = "write a number like `5`, `5.5`, `1/2` or `1-2`, optionally followed by `:unit`, or free text in braces like `{a pinch}`"
    if pos < len(text) and text[pos].isalpha():
        if pos > 0 and text[pos - 1].isdigit():
            help = "separate the unit from the number with `:`, as in `500:g`"
        elif not text[:pos].strip("~ \t\n"):
            help = f"wrap free text in braces, as in `{{{text[pos:]}}}`"
    return AmountError("invalid amount", (lead + span[0], lead + span[1]), label, help)


def parse_amount(text: str, *, is_part: bool, offset: int = 0) -> Amount:
    """Parse the text after `=` or `=-`; raises `AmountError` if it is malformed.

    `offset` is where `text` starts in `Step.text`; it only shifts `Quantity.unit_at`.
    """
    stripped = text.strip()
    lead = len(text) - len(text.lstrip())
    if not stripped:
        return Amount(None, is_part)
    try:
        node = _GRAMMAR["amount"].parse(stripped)
    except ParseError as exc:
        raise _invalid(stripped, exc.pos, lead) from None

    approximate = find_node(node, "approx") is not None
    if (text_node := find_node(node, "text")) is not None:
        content = _unwrap(text_node.text)
        if not content:
            raise AmountError(
                "empty amount text",
                (lead + text_node.start, lead + text_node.end),
                "expected text between the braces",
            )
        return Amount(Text(content), is_part, approximate)

    low = find_node(node, "low")
    high = find_node(node, "high")
    unit_node = find_node(node, "unit")
    assert low is not None
    low_value = _number(low, lead)
    value: Number | Range = low_value
    if high is not None:
        high_value = _number(high, lead)
        if low_value > high_value:
            raise AmountError(
                "invalid range",
                (lead + low.start, lead + high.end),
                "the start of the range is greater than its end",
            )
        value = Range(low_value, high_value)
    unit = None
    unit_at = None
    if unit_node is not None:
        unit = (
            _unwrap(unit_node.text)
            if unit_node.text.startswith("{")
            else unit_node.text
        )
        if not unit:
            raise AmountError(
                "empty unit",
                (lead + unit_node.start, lead + unit_node.end),
                "expected a unit between the braces",
            )
        unit_at = (offset + lead + unit_node.start, offset + lead + unit_node.end)
    return Amount(Quantity(value, unit, unit_at), is_part, approximate)


def _add(a: Number, b: Number) -> Number:
    if isinstance(a, Decimal) and isinstance(b, Decimal):
        return a + b
    # Decimals and fractions can't be added directly.
    return Fraction(a) + Fraction(b)


def _add_values(a: Number | Range, b: Number | Range) -> Number | Range:
    a_low, a_high = (a.low, a.high) if isinstance(a, Range) else (a, a)
    b_low, b_high = (b.low, b.high) if isinstance(b, Range) else (b, b)
    low, high = _add(a_low, b_low), _add(a_high, b_high)
    return Range(low, high) if isinstance(a, Range) or isinstance(b, Range) else low


def total(amounts: Iterable[Amount]) -> list[Amount]:
    """Sum what an ingredient needs; parts and "the rest" don't add to it.

    Quantities are summed per unit and ranges add end to end. The result is
    approximate if any of its parts is. Identical texts are kept once.
    """
    sums: dict[tuple[str, str | None], Amount] = {}
    for amount in amounts:
        if amount.is_part or amount.value is None:
            continue
        match amount.value:
            case Text(text=text):
                sums.setdefault(("text", text), amount)
            case Quantity(value=value, unit=unit):
                key = ("quantity", unit)
                previous = sums.get(key)
                if previous is None:
                    sums[key] = Amount(Quantity(value, unit), False, amount.approximate)
                    continue
                assert isinstance(previous.value, Quantity)
                summed = _add_values(previous.value.value, value)
                sums[key] = Amount(
                    Quantity(summed, unit),
                    False,
                    previous.approximate or amount.approximate,
                )
    return list(sums.values())


def format_number(number: Number) -> str:
    if isinstance(number, Fraction):
        whole, rest = divmod(number.numerator, number.denominator)
        if rest == 0:
            return str(whole)
        fraction = f"{rest}/{number.denominator}"
        return f"{whole} {fraction}" if whole else fraction
    return format(number.normalize(), "f")


def format_amount(amount: Amount, *, approximate: str = "ca.") -> str:
    """Display an amount, e.g. `500 g`, `1\u20132 tbsp` or `ca. 1/2 tsp`."""
    match amount.value:
        case None:
            return ""
        case Text(text=text):
            body = text
        case Quantity(value=value, unit=unit):
            if isinstance(value, Range):
                number = f"{format_number(value.low)}\u2013{format_number(value.high)}"
            else:
                number = format_number(value)
            body = f"{number} {unit}" if unit else number
    return f"{approximate} {body}" if amount.approximate else body
