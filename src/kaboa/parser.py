import re
from dataclasses import dataclass, field
from typing import Any

import yaml

_FRONTMATTER = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", re.DOTALL)
_STEP_SEPARATOR = re.compile(r"\n\s*\n")
# Not preceded by a word character, so e-mail addresses and `&#39;` are ignored.
_ELEMENT = re.compile(r"(?<![\w&])([@#])(?:([^\W\d]\w*)|\{([^{}]*)\})")


@dataclass
class Step:
    text: str
    ingredients: list[str] = field(default_factory=list)
    cookware: list[str] = field(default_factory=list)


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


def parse_step(text: str) -> Step:
    step = Step(text)
    for match in _ELEMENT.finditer(text):
        sigil, simple, braced = match.groups()
        if simple is not None:
            name = simple.replace("_", " ")
        else:
            # Amounts after `=` are not handled yet.
            name = braced.split("=", 1)[0].strip()
        (step.ingredients if sigil == "@" else step.cookware).append(name)
    return step


def parse(source: str) -> Recipe:
    metadata, body = split_frontmatter(source)
    chunks = _STEP_SEPARATOR.split(body.strip())
    return Recipe(metadata, [parse_step(chunk) for chunk in chunks if chunk])
