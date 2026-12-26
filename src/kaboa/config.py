"""This file contains the definition for the Kaboa configuration."""

import difflib
import re
from dataclasses import field, replace
from pathlib import Path
from typing import Annotated, Any, get_type_hints

import yaml
from pydantic import (
    AfterValidator,
    BeforeValidator,
    ConfigDict,
    Field,
    RootModel,
    ValidationError,
)
from pydantic.dataclasses import dataclass
from pydantic_core import ErrorDetails, PydanticCustomError
from pydantic_yaml import parse_yaml_raw_as, to_yaml_str
from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError
from yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode

from kaboa.errors import KaboaSyntaxError

CONFIG_NAME = "kaboa.yaml"

_STYLE_END = re.compile(r"</style", re.IGNORECASE)
_NULL = "tag:yaml.org,2002:null"


def _invalid(message: str, label: str, help: str | None = None) -> PydanticCustomError:
    """An error that is shown as `message`, pointing at the value with `label`."""
    return PydanticCustomError(
        "kaboa", "{label}", {"message": message, "label": label, "help": help}
    )


def _no_value_means_empty(value: Any) -> Any:
    """A section or mapping without a value, like `labels:`, keeps its defaults."""
    return {} if value is None else value


def _no_value_means_empty_list(value: Any) -> Any:
    return () if value is None else value


def _check_pattern(pattern: str) -> str:
    try:
        re.compile(pattern)
    except re.error as error:
        raise _invalid(
            "invalid pattern",
            error.msg,
            "patterns are regular expressions that must match a whole key",
        ) from None
    return pattern


def _check_template(text: str) -> str:
    if "{name}" not in text:
        raise _invalid(
            "invalid template",
            "the template must contain `{name}`",
            "`{name}` is replaced by the element's text, e.g. `**{name}**`",
        )
    return text


def _check_css(text: str) -> str:
    # The stylesheet is written into a `<style>` element.
    if _STYLE_END.search(text):
        raise _invalid("invalid css", "this would end the stylesheet early")
    return text


def _check_optional_css(text: str | None) -> str | None:
    return None if text is None else _check_css(text)


# A regular expression that must match a whole key.
_Pattern = Annotated[str, AfterValidator(_check_pattern)]
_Patterns = Annotated[tuple[_Pattern, ...], BeforeValidator(_no_value_means_empty_list)]
_Translations = Annotated[dict[str, str], BeforeValidator(_no_value_means_empty)]
# `{name}` stands for the element's text.
_Template = Annotated[str, AfterValidator(_check_template)]
_Css = Annotated[str, AfterValidator(_check_css)]
_OptionalCss = Annotated[str | None, AfterValidator(_check_optional_css)]
_Paths = Annotated[tuple[str, ...], BeforeValidator(_no_value_means_empty_list)]


def _dashed(default: Any, name: str) -> Any:
    """An option that is written with dashes in the file."""
    return Field(default, validation_alias=name, serialization_alias=name)


# The options of `HtmlConfig` are written with dashes, so they have aliases.
_MODEL = ConfigDict(
    extra="forbid",
    coerce_numbers_to_str=True,
    validate_by_name=True,
    validate_by_alias=True,
)


@dataclass(frozen=True, config=_MODEL)
class Labels:
    """Natural language labels for various terms in compiled recipes."""

    ingredients: str = "Ingredients"
    cookware: str = "Cookware"
    steps: str = "Steps"
    ingredient: str = "Ingredient"
    amount: str = "Amount"
    used_in: str = "Steps"
    approximate: str = "ca."


@dataclass(frozen=True, config=_MODEL)
class MarkdownConfig:
    """Template strings for Markdown formatting."""

    ingredient: _Template = "**{name}**"
    cookware: _Template = "*{name}*"


@dataclass(frozen=True, config=_MODEL)
class HtmlConfig:
    """Style configuration for HTML output.

    The stylesheet is `css` and the content of `css-files` if any of them is
    given, else the default stylesheet. `extra-css` and the content of
    `extra-css-files` are added at the end. The options can be combined.
    """

    # Replaces the default stylesheet.
    css: _OptionalCss = None
    # Added at the end of the stylesheet.
    extra_css: _Css = _dashed("", "extra-css")
    # Replace the default stylesheet, after `css`. Relative to the configuration file.
    css_files: _Paths = _dashed((), "css-files")
    # Added at the end of the stylesheet, after `extra-css`. Relative to the
    # configuration file.
    extra_css_files: _Paths = _dashed((), "extra-css-files")


@dataclass(frozen=True, config=_MODEL)
class MetadataConfig:
    """Configuration for metadata handling in kaboa."""

    # allowlist and denylist for frontmatter keys.
    # the content is regular expressions that must match the whole key.
    allow: _Patterns = (".*",)
    deny: _Patterns = ()
    # Shown instead of a key; any key can have one.
    labels: _Translations = field(default_factory=dict)


@dataclass(frozen=True, config=_MODEL)
class Config:
    """Configuration for Kaboa, including labels, metadata, and formatting options."""

    labels: Annotated[Labels, BeforeValidator(_no_value_means_empty)] = field(
        default_factory=Labels
    )
    metadata: Annotated[MetadataConfig, BeforeValidator(_no_value_means_empty)] = field(
        default_factory=MetadataConfig
    )
    markdown: Annotated[MarkdownConfig, BeforeValidator(_no_value_means_empty)] = field(
        default_factory=MarkdownConfig
    )
    html: Annotated[HtmlConfig, BeforeValidator(_no_value_means_empty)] = field(
        default_factory=HtmlConfig
    )


# pydantic-yaml reads and writes models, so the dataclass goes in a model.
_Document = RootModel[Config]


def find_config(start: Path) -> Path | None:
    """Look for `kaboa.yaml` in `start` and its parent directories."""
    for directory in (start, *start.parents):
        candidate = directory / CONFIG_NAME
        if candidate.is_file():
            return candidate
    return None


def dump_config(config: Config) -> str:
    """The configuration as the YAML of a `kaboa.yaml`."""
    writer = YAML(typ="safe", pure=True)
    # Keep the order of the fields instead of sorting the keys.
    writer.sort_base_mapping_type_on_output = False
    return to_yaml_str(_Document(config), by_alias=True, custom_yaml_writer=writer)


def _node_at(root: Node, loc: tuple[str | int, ...]) -> tuple[Node, Node | None]:
    """The YAML node at a location, and the key node that names it.

    Stops at the last node that exists if the location goes further.
    """
    node, key = root, None
    for part in loc:
        if isinstance(node, MappingNode):
            for key_node, value_node in node.value:
                if isinstance(key_node, ScalarNode) and key_node.value == str(part):
                    node, key = value_node, key_node
                    break
            else:
                break
        elif isinstance(node, SequenceNode) and isinstance(part, int):
            if part >= len(node.value):
                break
            node, key = node.value[part], None
        else:
            break
    return node, key


def _known_options(loc: tuple[str | int, ...]) -> list[str]:
    """The names of the options in the section at `loc`."""
    section: Any = Config
    for part in loc:
        section = get_type_hints(section)[str(part)]
    return [
        str(info.validation_alias or name)
        for name, info in section.__pydantic_fields__.items()
    ]


def _explain(error: ErrorDetails) -> tuple[str, str, str | None]:
    """The message, label and help for an error of the model."""
    loc = error["loc"]
    match error["type"]:
        case "kaboa":
            context = error["ctx"]
            return context["message"], error["msg"], context["help"]
        case "unexpected_keyword_argument":
            known = _known_options(loc[:-1])
            guess = difflib.get_close_matches(str(loc[-1]), known, n=1)
            help = (
                f"did you mean `{guess[0]}`?"
                if guess
                else "expected one of " + ", ".join(f"`{name}`" for name in known)
            )
            return f"unknown option `{loc[-1]}`", "not a known option", help
        case "dataclass_type":
            where = loc[-1] if loc else "configuration"
            return "expected a mapping", f"`{where}` holds nested options", None
        case "dict_type":
            return "expected a mapping", "this should map keys to their labels", None
        case "string_type":
            return "expected a string", "this is not a string", None
        case "tuple_type":
            if str(loc[-1]).endswith("css-files"):
                return (
                    "expected a list",
                    "this is not a list of files",
                    'write a list, e.g. `["style.css"]`',
                )
            return (
                "expected a list",
                "this is not a list of patterns",
                'write a list, e.g. `["servings", "time.*"]`',
            )
    return "invalid value", error["msg"], None


def _error_at(
    node: Node,
    source: str,
    path: str,
    message: str,
    label: str,
    help: str | None = None,
) -> KaboaSyntaxError:
    start = node.start_mark.index
    span = (start, max(node.end_mark.index, start + 1))
    return KaboaSyntaxError(message, source, span, label, path=path, help=help)


def _diagnose(
    errors: list[ErrorDetails], root: Node, source: str, path: str
) -> KaboaSyntaxError:
    """Show the first of the errors in the file, like the parser does."""
    found = []
    for error in errors:
        node, key = _node_at(root, error["loc"])
        if error["type"] == "unexpected_keyword_argument" and key is not None:
            node = key
        found.append((node.start_mark.index, node, error))
    _, node, error = min(found, key=lambda item: item[0])
    return _error_at(node, source, path, *_explain(error))


def _invalid_yaml(source: str, error: Exception, path: str) -> KaboaSyntaxError:
    mark = getattr(error, "problem_mark", None)
    at = min(mark.index if mark else 0, max(len(source.rstrip()) - 1, 0))
    problem = getattr(error, "problem", None) or str(error)
    label = problem.splitlines()[0] if problem else "invalid YAML"
    return KaboaSyntaxError(
        "invalid YAML in configuration", source, (at, at + 1), label, path=path
    )


def _read_stylesheets(
    names: tuple[str, ...],
    option: str,
    directory: Path,
    root: Node,
    source: str,
    path: str,
) -> list[str]:
    """The content of the files, which are relative to the configuration file."""
    texts = []
    for index, name in enumerate(names):
        node, _ = _node_at(root, ("html", option, index))
        try:
            text = (directory / name).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            reason = getattr(error, "strerror", None) or "this is not UTF-8 text"
            raise _error_at(
                node,
                source,
                path,
                "cannot read stylesheet",
                reason,
                "paths are relative to the configuration file",
            ) from None
        if _STYLE_END.search(text):
            raise _error_at(
                node,
                source,
                path,
                "invalid css",
                "this file would end the stylesheet early",
            )
        texts.append(text)
    return texts


def _with_stylesheets(config: Config, root: Node, source: str, path: Path) -> Config:
    """Put the content of the stylesheet files into `css` and `extra-css`."""
    html = config.html
    if not (html.css_files or html.extra_css_files):
        return config
    where = (path.parent, root, source, str(path))
    files = _read_stylesheets(html.css_files, "css-files", *where)
    extra_files = _read_stylesheets(html.extra_css_files, "extra-css-files", *where)
    css = html.css
    if css is not None or files:
        css = "\n".join(filter(None, [css, *files]))
    extra_css = "\n".join(filter(None, [html.extra_css, *extra_files]))
    return replace(
        config,
        html=replace(
            html,
            css=css,
            extra_css=extra_css,
            css_files=(),
            extra_css_files=(),
        ),
    )


def load_config(path: Path) -> Config:
    """Read a configuration file; raises `KaboaSyntaxError` if it is invalid.

    The stylesheet files that it lists are read too.
    """
    source = path.read_text(encoding="utf-8")
    # The nodes know where each value is, which the model errors point to.
    try:
        root = yaml.compose(source)
    except yaml.YAMLError as error:
        raise _invalid_yaml(source, error, str(path)) from None
    if root is None or (isinstance(root, ScalarNode) and root.tag == _NULL):
        return Config()
    try:
        config = parse_yaml_raw_as(_Document, source).root
    except YAMLError as error:
        raise _invalid_yaml(source, error, str(path)) from None
    except ValidationError as error:
        raise _diagnose(error.errors(), root, source, str(path)) from None
    return _with_stylesheets(config, root, source, path)
