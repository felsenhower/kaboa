"""This file contains the definition for the Kaboa configuration."""

import difflib
import re
from dataclasses import dataclass, field, fields, replace
from pathlib import Path
from typing import Any

import yaml
from yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode

from kaboa.errors import KaboaSyntaxError

CONFIG_NAME = "kaboa.yaml"


@dataclass(frozen=True)
class Labels:
    """Natural language labels for various terms in compiled recipes."""

    ingredients: str = "Ingredients"
    cookware: str = "Cookware"
    steps: str = "Steps"
    ingredient: str = "Ingredient"
    amount: str = "Amount"
    used_in: str = "Steps"
    approximate: str = "ca."


@dataclass(frozen=True)
class MarkdownConfig:
    """Template strings for Markdown formatting."""

    # `{name}` stands for the element's text.
    ingredient: str = "**{name}**"
    cookware: str = "*{name}*"


@dataclass(frozen=True)
class HtmlConfig:
    """Style configuration for HTML output."""

    ingredient_color: str = r"hsl(30deg 100% 45%)"
    cookware_color: str = r"hsl(190deg 100% 30%)"
    # Appended to the default stylesheet.
    css: str = ""


@dataclass(frozen=True)
class MetadataConfig:
    """Configuration for metadata handling in kaboa."""

    # allowlist and denylist for frontmatter keys.
    # the content is regular expressions that must match the whole key.
    allow: tuple[str, ...] = (".*",)
    deny: tuple[str, ...] = ()
    # Shown instead of a key; any key can have one.
    labels: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Config:
    """Configuration for Kaboa, including labels, metadata, and formatting options."""

    labels: Labels = field(default_factory=Labels)
    metadata: MetadataConfig = field(default_factory=MetadataConfig)
    markdown: MarkdownConfig = field(default_factory=MarkdownConfig)
    html: HtmlConfig = field(default_factory=HtmlConfig)


# Nested mappings are sections; strings name the validator of a value.
_SCHEMA: dict[str, Any] = {
    "labels": {field.name: "string" for field in fields(Labels)},
    "metadata": {"allow": "patterns", "deny": "patterns", "labels": "translations"},
    "markdown": {"ingredient": "template", "cookware": "template"},
    "html": {
        "colors": {"ingredient": "color", "cookware": "color"},
        "css": "css",
    },
}

# Hex, named and functional colors; anything else could break out of the stylesheet.
_COLOR = re.compile(
    r"#[0-9a-fA-F]{3,8}|[a-zA-Z]+|(?:rgb|rgba|hsl|hsla|hwb|lab|lch|oklab|oklch)\([\w\s.,%/+-]*\)"
)
_NULL = "tag:yaml.org,2002:null"


def find_config(start: Path) -> Path | None:
    """Look for `kaboa.yaml` in `start` and its parent directories."""
    for directory in (start, *start.parents):
        candidate = directory / CONFIG_NAME
        if candidate.is_file():
            return candidate
    return None


class _Reader:
    def __init__(self, source: str, path: str | None) -> None:
        self.source = source
        self.path = path

    def error(
        self, message: str, node: Node, label: str, help: str | None = None
    ) -> KaboaSyntaxError:
        start = node.start_mark.index
        span = (start, max(node.end_mark.index, start + 1))
        return KaboaSyntaxError(
            message, self.source, span, label, path=self.path, help=help
        )

    def read(self, node: Node, schema: dict[str, Any], where: str) -> dict[str, Any]:
        if isinstance(node, ScalarNode) and node.tag == _NULL:
            return {}
        if not isinstance(node, MappingNode):
            raise self.error(
                "expected a mapping", node, f"`{where}` holds nested options"
            )
        result: dict[str, Any] = {}
        for key_node, value_node in node.value:
            key = key_node.value if isinstance(key_node, ScalarNode) else None
            if key not in schema:
                raise self._unknown_key(key_node, key, schema)
            entry = schema[key]
            if isinstance(entry, dict):
                result[key] = self.read(value_node, entry, key)
            else:
                result[key] = getattr(self, f"_{entry}")(value_node)
        return result

    def _unknown_key(
        self, node: Node, key: Any, schema: dict[str, Any]
    ) -> KaboaSyntaxError:
        known = ", ".join(f"`{name}`" for name in schema)
        guess = difflib.get_close_matches(str(key), schema, n=1)
        help = f"did you mean `{guess[0]}`?" if guess else f"expected one of {known}"
        return self.error(f"unknown option `{key}`", node, "not a known option", help)

    def _string(self, node: Node) -> str:
        if not isinstance(node, ScalarNode) or node.tag == _NULL:
            raise self.error("expected a string", node, "this is not a string")
        return node.value

    def _patterns(self, node: Node) -> tuple[str, ...]:
        if isinstance(node, ScalarNode) and node.tag == _NULL:
            return ()
        if not isinstance(node, SequenceNode):
            raise self.error(
                "expected a list",
                node,
                "this is not a list of patterns",
                'write a list, e.g. `["servings", "time.*"]`',
            )
        patterns = []
        for item in node.value:
            pattern = self._string(item)
            try:
                re.compile(pattern)
            except re.error as error:
                raise self.error(
                    "invalid pattern",
                    item,
                    error.msg,
                    "patterns are regular expressions that must match a whole key",
                ) from None
            patterns.append(pattern)
        return tuple(patterns)

    def _translations(self, node: Node) -> dict[str, str]:
        if isinstance(node, ScalarNode) and node.tag == _NULL:
            return {}
        if not isinstance(node, MappingNode):
            raise self.error(
                "expected a mapping", node, "this should map keys to their labels"
            )
        return {self._string(key): self._string(value) for key, value in node.value}

    def _template(self, node: Node) -> str:
        text = self._string(node)
        if "{name}" not in text:
            raise self.error(
                "invalid template",
                node,
                "the template must contain `{name}`",
                "`{name}` is replaced by the element's text, e.g. `**{name}**`",
            )
        return text

    def _color(self, node: Node) -> str:
        text = self._string(node).strip()
        if not _COLOR.fullmatch(text):
            raise self.error(
                "invalid color",
                node,
                "not a CSS color",
                "use a color like `#9a6700`, `rebeccapurple` or `rgb(10 20 30)`",
            )
        return text

    def _css(self, node: Node) -> str:
        text = self._string(node)
        if re.search(r"</style", text, re.IGNORECASE):
            raise self.error("invalid css", node, "this would end the stylesheet early")
        return text


def load_config(path: Path) -> Config:
    """Read a configuration file; raises `KaboaSyntaxError` if it is invalid."""
    source = path.read_text(encoding="utf-8")
    reader = _Reader(source, str(path))
    try:
        root = yaml.compose(source)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        at = min(mark.index if mark else 0, max(len(source.rstrip()) - 1, 0))
        problem = getattr(exc, "problem", None) or str(exc)
        label = problem.splitlines()[0] if problem else "invalid YAML"
        raise KaboaSyntaxError(
            "invalid YAML in configuration",
            source,
            (at, at + 1),
            label,
            path=str(path),
        ) from None
    if root is None:
        return Config()

    data = reader.read(root, _SCHEMA, "configuration")
    html = data.get("html", {})
    colors = html.get("colors", {})
    overrides = {
        "css": html.get("css"),
        "ingredient_color": colors.get("ingredient"),
        "cookware_color": colors.get("cookware"),
    }
    return Config(
        labels=replace(Labels(), **data.get("labels", {})),
        metadata=replace(MetadataConfig(), **data.get("metadata", {})),
        markdown=replace(MarkdownConfig(), **data.get("markdown", {})),
        html=replace(
            HtmlConfig(), **{k: v for k, v in overrides.items() if v is not None}
        ),
    )
