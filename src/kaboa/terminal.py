import typing
from typing import ClassVar

from markdown_it.token import Token
from rich.console import Console, JustifyMethod
from rich.markdown import Heading, Markdown
from rich.theme import Theme

from kaboa.config import Config
from kaboa.parser import Recipe
from kaboa.render import render_markdown_with_spans

THEME = Theme(
    {
        "markdown.kaboa-ingredient": "bold yellow",
        "markdown.kaboa-cookware": "bold green",
    }
)

_CLASSES = ("kaboa-ingredient", "kaboa-cookware")


def _span_class(html: str) -> str | None:
    """The Kaboa class of an opening `<span>`, if it has one."""
    for name in _CLASSES:
        if html.startswith(f'<span class="{name}"') and html.endswith(">"):
            return name
    return None


def _retag(tokens: list[Token]) -> None:
    """Turn the inline `<span>` tags of Kaboa elements into styled inline tokens."""
    for token in tokens:
        if token.type != "inline" or not token.children:
            continue
        # One entry per open `<span>`; only ours have a name.
        open_spans: list[str | None] = []
        for child in token.children:
            if child.type != "html_inline":
                continue
            if child.content.startswith("<span"):
                name = _span_class(child.content)
                open_spans.append(name)
                if name:
                    child.type, child.tag, child.nesting = f"{name}_open", name, 1
            elif (
                child.content == "</span>" and open_spans and (name := open_spans.pop())
            ):
                child.type, child.tag, child.nesting = f"{name}_close", name, -1


class _Heading(Heading):
    # Rich centers level 1 headings.
    LEVEL_ALIGN: ClassVar[dict[str, JustifyMethod]] = {
        f"h{level}": "left" for level in range(1, 7)
    }


class _Markdown(Markdown):
    elements: typing.ClassVar = {**Markdown.elements, "heading_open": _Heading}
    # Rich styles inline tokens with these tags as `markdown.<tag>`.
    inlines = Markdown.inlines | set(_CLASSES)

    def __init__(self, markup: str) -> None:
        super().__init__(markup)
        _retag(self.parsed)


def print_recipe(
    recipe: Recipe, *, config: Config | None = None, console: Console | None = None
) -> None:
    console = console or Console(theme=THEME)
    console.print(_Markdown(render_markdown_with_spans(recipe, config=config)))
