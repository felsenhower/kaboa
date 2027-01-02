import html
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from typing import Any

import comrak
from bs4 import BeautifulSoup, NavigableString, PageElement, Tag
from bs4.formatter import HTMLFormatter

from kaboa.amounts import format_amount, total
from kaboa.config import Config, MarkdownConfig, MetadataConfig
from kaboa.parser import (
    HTML_COMMENT,
    HTML_HEADING,
    CookwareUsage,
    IngredientUsage,
    Recipe,
    Step,
    name_key,
)


@dataclass(frozen=True)
class Style:
    """How Kaboa elements are written into the Markdown."""

    ingredient: Callable[[IngredientUsage, str], str]
    cookware: Callable[[CookwareUsage, str], str]


def _markdown_style(config: MarkdownConfig) -> Style:
    return Style(
        ingredient=lambda usage, key: config.ingredient.replace("{name}", usage.name),
        cookware=lambda usage, key: config.cookware.replace("{name}", usage.name),
    )


def _span(css_class: str, attributes: dict[str, str], content: str) -> str:
    data = "".join(
        f' {name}="{html.escape(value)}"' for name, value in attributes.items()
    )
    return f'<span class="{css_class}"{data}>{content}</span>'


def _html_style(approximate: str) -> Style:
    def ingredient(usage: IngredientUsage, key: str) -> str:
        attributes = {"data-ingredient": key}
        if usage.produced:
            attributes["data-produced"] = "true"
        if usage.amount is not None:
            if usage.amount.is_part:
                attributes["data-part"] = "true"
            if amount := format_amount(usage.amount, approximate=approximate):
                attributes["data-amount"] = amount
        return _span("kaboa-ingredient", attributes, usage.name)

    return Style(
        ingredient=ingredient,
        cookware=lambda usage, key: _span(
            "kaboa-cookware", {"data-cookware": key}, usage.name
        ),
    )


# Shown in this order before any other keys.
_METADATA_ORDER = [
    "author",
    "source",
    "servings",
    "serves",
    "yield",
    "course",
    "category",
    "cuisine",
    "diet",
    "difficulty",
    "time",
    "time required",
    "duration",
    "prep time",
    "cook time",
    "locale",
    "tags",
]
_DESCRIPTION_KEYS = ("description", "introduction")
_IMAGE_KEYS = ("image", "images", "picture", "pictures")


def _format_value(value: Any) -> str:
    if isinstance(value, (list, tuple)):
        return ", ".join(_format_value(item) for item in value)
    if isinstance(value, dict):
        if isinstance(value.get("name"), str) and isinstance(value.get("url"), str):
            return f"[{value['name']}]({value['url']})"
        return ", ".join(f"{key}: {_format_value(item)}" for key, item in value.items())
    return "" if value is None else " ".join(str(value).split())


def _label(key: str, translations: dict[str, str]) -> str:
    if key in translations:
        return translations[key]
    text = " ".join(key.replace(".", " ").replace("_", " ").replace("-", " ").split())
    return text[:1].upper() + text[1:]


def _visible_metadata(recipe: Recipe, config: MetadataConfig) -> dict[str, Any]:
    """The front matter keys that are allowed and not denied."""
    allow = [re.compile(pattern) for pattern in config.allow]
    deny = [re.compile(pattern) for pattern in config.deny]
    visible = {}
    for key, value in recipe.metadata.items():
        name = str(key)
        if any(p.fullmatch(name) for p in allow) and not any(
            p.fullmatch(name) for p in deny
        ):
            visible[name] = value
    return visible


def _display_title(recipe: Recipe, metadata: dict[str, Any]) -> str | None:
    """The text of the first level 1 heading, else the `title` if it is visible."""
    heading = next(
        (s.heading for s in recipe.steps if s.heading and s.heading.level == 1), None
    )
    if heading and heading.text:
        return heading.text
    title = metadata.get("title")
    return str(title) if title is not None else None


def _header(metadata: dict[str, Any], title: str | None) -> str:
    parts = [title] if title else []
    parts += [
        _format_value(metadata[key]) for key in _DESCRIPTION_KEYS if key in metadata
    ]
    for key in _IMAGE_KEYS:
        value = metadata.get(key)
        for url in value if isinstance(value, list) else [value]:
            if url:
                parts.append(f"![]({url})")
    return "\n\n".join(parts)


def _metadata(metadata: dict[str, Any], translations: dict[str, str]) -> str:
    skipped = {"title", *_DESCRIPTION_KEYS, *_IMAGE_KEYS}
    keys = [key for key in _METADATA_ORDER if key in metadata]
    keys += [key for key in metadata if key not in keys and key not in skipped]
    lines = []
    for key in keys:
        if value := _format_value(metadata[key]):
            lines.append(f"- **{_label(key, translations)}:** {value}")
    return "\n".join(lines)


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _table(header: list[str], rows: Iterable[list[str]]) -> str:
    lines = [
        "| " + " | ".join(header) + " |",
        "|" + "|".join(" --- " for _ in header) + "|",
    ]
    lines += ["| " + " | ".join(_cell(cell) for cell in row) + " |" for row in rows]
    return "\n".join(lines)


def _step_numbers(usages: Iterable[Any], numbers: dict[int, int]) -> str:
    used = sorted({numbers[u.step] for u in usages if u.step in numbers})
    return ", ".join(map(str, used))


def _shown(own: str | None, declared: str | None, name: str) -> str:
    """The text of a usage: its own `|`, else the declaration's, else its name."""
    for text in (own, declared):
        if text is not None:
            return text
    return name


def _transpile(step: Step, style: Style, recipe: Recipe) -> str:
    """Replace the Kaboa elements in a step with Markdown and drop hidden lines."""
    text = step.text
    edits: list[tuple[int, int, str]] = []
    for usage in step.ingredients:
        if not step.is_hidden(usage.used_at):
            key = name_key(usage.name)
            declared = recipe.ingredients.get(key)
            shown = _shown(usage.text, declared.text if declared else None, usage.name)
            replacement = style.ingredient(replace(usage, name=shown), key)
            edits.append((*usage.used_at, replacement))
    for cookware in step.cookware:
        if not step.is_hidden(cookware.used_at):
            key = name_key(cookware.name)
            item = recipe.cookware.get(key)
            shown = _shown(cookware.text, item.text if item else None, cookware.name)
            replacement = style.cookware(replace(cookware, name=shown), key)
            edits.append((*cookware.used_at, replacement))
    for start, end in step.hidden:
        # Drop the whole line, so no blank line is left that would split the step.
        while start > 0 and text[start - 1] in " \t":
            start -= 1
        edits.append((start, end + 1 if text[end : end + 1] == "\n" else end, ""))
    if step.arrow:
        edits.append((*step.arrow, "\u2192"))

    pieces = []
    position = 0
    for start, end, replacement in sorted(edits):
        pieces += [HTML_COMMENT.sub("", text[position:start]), replacement]
        position = end
    pieces.append(HTML_COMMENT.sub("", text[position:]))
    return "".join(pieces).strip()


def _numbered(number: int, text: str) -> str:
    prefix = f"{number}. "
    return prefix + ("\n" + " " * len(prefix)).join(text.split("\n"))


def _heading(step: Step, style: Style, recipe: Recipe) -> str:
    """A heading block as Markdown, written with `#`.

    Levels 2 to 6 move one level down, since the generated sections use level 2.
    """
    text = _transpile(step, style, recipe)
    assert step.heading is not None
    if html_heading := HTML_HEADING.fullmatch(text):
        inner = " ".join(html_heading.group(2).split())
    elif "\n" in text:
        # Setext: the text, then an underline.
        inner = text.split("\n", 1)[0].strip()
    else:
        inner = re.sub(r"^ {0,3}#{1,6}[ \t]*", "", text)
        inner = re.sub(r"(?:^|[ \t]+)#+$", "", inner).strip()
    level = step.heading.level
    level = min(level + 1, 6) if level >= 2 else level
    return f"{'#' * level} {inner}".rstrip()


@dataclass(frozen=True)
class Section:
    name: str
    markdown: str


def _sections(recipe: Recipe, style: Style, config: Config) -> list[Section]:
    labels = config.labels
    numbers: dict[int, int] = {}
    for index, step in enumerate(recipe.steps):
        if step.kind == "step":
            numbers[index] = len(numbers) + 1

    title_block = next(
        (i for i, s in enumerate(recipe.steps) if s.heading and s.heading.level == 1),
        None,
    )
    metadata = _visible_metadata(recipe, config.metadata)
    title = None
    title_step = recipe.steps[title_block] if title_block is not None else None
    if title_step and title_step.heading and title_step.heading.text:
        title = _heading(title_step, style, recipe)
    elif display_title := _display_title(recipe, metadata):
        title = f"# {display_title}"

    sections = [
        Section("header", _header(metadata, title)),
        Section("metadata", _metadata(metadata, config.metadata.labels)),
    ]

    rows = []
    for key, ingredient in recipe.ingredients.items():
        # Intermediate results are made along the way, not bought.
        if ingredient.is_intermediate:
            continue
        shown = IngredientUsage(ingredient.list_name, (0, 0))
        amounts = [
            u.usage.amount
            for u in ingredient.usages
            if u.usage.amount and not u.usage.produced
        ]
        shown_total = " + ".join(
            format_amount(amount, approximate=labels.approximate)
            for amount in total(amounts)
        )
        rows.append(
            [
                style.ingredient(shown, key),
                shown_total,
                _step_numbers(
                    [u for u in ingredient.usages if not u.usage.produced], numbers
                ),
            ]
        )
    if rows:
        table = _table([labels.ingredient, labels.amount, labels.used_in], rows)
        sections.append(
            Section("ingredients-list", f"## {labels.ingredients}\n\n{table}")
        )

    if recipe.cookware:
        cookware_rows = [
            [
                style.cookware(CookwareUsage(item.list_name, (0, 0)), key),
                _step_numbers(item.usages, numbers),
            ]
            for key, item in recipe.cookware.items()
        ]
        table = _table([labels.cookware, labels.used_in], cookware_rows)
        sections.append(Section("cookware-list", f"## {labels.cookware}\n\n{table}"))

    blocks = []
    for index, step in enumerate(recipe.steps):
        if step.kind == "declaration" or index == title_block:
            continue
        if step.kind == "heading":
            blocks.append(_heading(step, style, recipe))
        else:
            blocks.append(_numbered(numbers[index], _transpile(step, style, recipe)))
    if blocks:
        blocks.insert(0, f"## {labels.steps}")
        sections.append(Section("steps", "\n\n".join(blocks)))
    return [section for section in sections if section.markdown]


def render_markdown(recipe: Recipe, *, config: Config | None = None) -> str:
    config = config or Config()
    sections = _sections(recipe, _markdown_style(config.markdown), config)
    return "\n\n".join(section.markdown for section in sections) + "\n"


def render_markdown_with_spans(recipe: Recipe, *, config: Config | None = None) -> str:
    """Markdown whose Kaboa elements are inline HTML spans, for renderers that style them."""
    config = config or Config()
    sections = _sections(recipe, _html_style(config.labels.approximate), config)
    return "\n\n".join(section.markdown for section in sections) + "\n"


_CSS = """\
:root {
    --kaboa-ingredient: hsl(30deg 100% 45%);
    --kaboa-cookware: hsl(190deg 100% 30%);
    --kaboa-ingredient-bg: rgb(from var(--kaboa-ingredient) r g b / 12%);
    --kaboa-cookware-bg: rgb(from var(--kaboa-cookware) r g b / 12%);
}

body {
    font-family: system-ui, sans-serif;
    max-width: 48rem;
    margin: 2rem auto;
    padding: 0 1rem;
    line-height: 1.5;
}

table {
    border-collapse: collapse;
    margin: 1rem 0;
}

th, td {
    border: 1px solid #ccc;
    padding: 0.25rem 0.75rem;
    text-align: left;
}

.kaboa-ingredient {
    color: var(--kaboa-ingredient);
    background-color: var(--kaboa-ingredient-bg);
    font-weight: 600;
    border-radius: 6px;
    padding: 1px 6px;
}

.kaboa-cookware {
    color: var(--kaboa-cookware);
    background-color: var(--kaboa-cookware-bg);
    font-weight: 600;
    border-radius: 6px;
    padding: 1px 6px;
}
"""


def _escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


class _Formatter(HTMLFormatter):
    def attributes(self, tag: Tag) -> Iterable[tuple[str, Any]]:
        # Not sorted by name, as bs4 does by default.
        return list(tag.attrs.items())


# Writes the markup like comrak does.
_FORMATTER = _Formatter(entity_substitution=_escape, void_element_close_prefix=" /")
_BLOCK_TAGS = frozenset(
    [
        "address",
        "article",
        "aside",
        "blockquote",
        "details",
        "dialog",
        "div",
        "dl",
        "fieldset",
        "figure",
        "footer",
        "form",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "hr",
        "main",
        "menu",
        "nav",
        "ol",
        "p",
        "pre",
        "section",
        "table",
        "ul",
    ]
)


def _wrap_run(soup: BeautifulSoup, run: list[PageElement]) -> bool:
    """Put a run of inline nodes into a `<p>`, unless it is only whitespace."""

    def blank(node: PageElement) -> bool:
        return type(node) is NavigableString and not node.strip()

    while run and blank(run[0]):
        run.pop(0)
    while run and blank(run[-1]):
        run.pop()
    if not run:
        return False
    paragraph = soup.new_tag("p")
    run[0].insert_before(paragraph)
    for node in run:
        paragraph.append(node.extract())
    last = paragraph.contents[-1]
    if type(last) is NavigableString:
        last.replace_with(last.rstrip())
    # Like the items of a loose list.
    if not isinstance(paragraph.previous_sibling, NavigableString) or not (
        paragraph.previous_sibling.endswith("\n")
    ):
        paragraph.insert_before("\n")
    if not isinstance(paragraph.next_sibling, NavigableString) or not (
        paragraph.next_sibling.startswith("\n")
    ):
        paragraph.insert_after("\n")
    return True


def _wrap_steps_in_paragraphs(body: str) -> str:
    """Make every step a paragraph.

    Markdown leaves the text of a tight list item bare, which is the case for a
    step that has no sibling in its list. Only the inline content that is not
    in a block element yet is wrapped, so that no paragraph ends up in another.
    """
    soup = BeautifulSoup(body, "html.parser")
    changed = False
    for item in soup.select("section.kaboa-steps > ol > li"):
        run: list[PageElement] = []
        for child in [*item.children, None]:
            if child is None or (isinstance(child, Tag) and child.name in _BLOCK_TAGS):
                changed |= _wrap_run(soup, run)
                run = []
            else:
                run.append(child)
    # Serializing may reformat markup that the recipe wrote itself.
    return soup.decode(formatter=_FORMATTER) if changed else body


def render_html(recipe: Recipe, *, config: Config | None = None) -> str:
    """Render a full HTML page; the recipe's own HTML is kept, so only render trusted recipes."""
    config = config or Config()
    sections = _sections(recipe, _html_style(config.labels.approximate), config)
    markdown = "\n\n".join(
        f'<section class="kaboa-{section.name}">\n\n{section.markdown}\n\n</section>'
        for section in sections
    )
    extensions = comrak.ExtensionOptions()
    extensions.table = True
    extensions.strikethrough = True
    extensions.footnotes = True
    options = comrak.RenderOptions()
    options.unsafe_ = True
    body = comrak.render_markdown(
        markdown, extension_options=extensions, render_options=options
    )
    body = _wrap_steps_in_paragraphs(body)

    locale = recipe.metadata.get("locale")
    lang = f' lang="{html.escape(str(locale).replace("_", "-"))}"' if locale else ""
    title = html.escape(
        _display_title(recipe, _visible_metadata(recipe, config.metadata)) or "Recipe"
    )
    css = "\n".join(
        part
        for part in (
            _CSS if config.html.css is None else config.html.css,
            config.html.extra_css,
        )
        if part
    )
    return (
        "<!doctype html>\n"
        f'<html{lang}>\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{title}</title>\n<style>\n{css}\n</style>\n</head>\n"
        f'<body>\n<article class="kaboa-recipe">\n{body}</article>\n</body>\n</html>\n'
    )
