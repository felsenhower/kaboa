import io

import pytest
from rich.console import Console

import kaboa
from kaboa.config import Config, MetadataConfig, load_config
from kaboa.errors import KaboaSyntaxError
from kaboa.parser import parse
from kaboa.render import render_html, render_markdown
from kaboa.terminal import THEME, print_recipe

FRONT_MATTER = """\
---
title: Pasta
description: Quick and easy.
servings: 2
source: Grandma
tags: [dinner, quick]
prep time: 10 minutes
locale: de_DE
image: https://example.org/pasta.jpg
---

Boil @water.
"""


def config(**metadata):
    return Config(metadata=MetadataConfig(**metadata))


def markdown(**metadata):
    return render_markdown(parse(FRONT_MATTER), config=config(**metadata))


def bullets(text):
    return [line for line in text.splitlines() if line.startswith("- **")]


def write_config(tmp_path, text):
    path = tmp_path / "kaboa.yaml"
    path.write_text(text)
    return path


def test_defaults_show_every_key():
    assert MetadataConfig() == MetadataConfig((".*",), (), {})
    text = markdown()
    assert text.startswith(
        "# Pasta\n\nQuick and easy.\n\n![](https://example.org/pasta.jpg)"
    )
    assert bullets(text) == [
        "- **Source:** Grandma",
        "- **Servings:** 2",
        "- **Prep time:** 10 minutes",
        "- **Locale:** de_DE",
        "- **Tags:** dinner, quick",
    ]


def test_allow_limits_the_keys():
    text = markdown(allow=("servings", "tags"))
    assert bullets(text) == ["- **Servings:** 2", "- **Tags:** dinner, quick"]
    assert "Pasta" not in text and "Quick and easy" not in text and "![](" not in text


def test_deny_removes_keys():
    text = markdown(deny=("source", "tags"))
    assert [b.split(":")[0] for b in bullets(text)] == [
        "- **Servings",
        "- **Prep time",
        "- **Locale",
    ]
    assert text.startswith("# Pasta\n")


def test_deny_wins_over_allow():
    assert (
        bullets(markdown(allow=(".*",), deny=("servings",)))[1] != "- **Servings:** 2"
    )
    assert bullets(markdown(allow=("servings",), deny=("servings",))) == []


def test_patterns_are_regular_expressions_that_match_the_whole_key():
    assert bullets(markdown(allow=("serv.*",))) == ["- **Servings:** 2"]
    assert bullets(markdown(allow=("time",))) == []
    assert bullets(markdown(allow=(".*time",))) == ["- **Prep time:** 10 minutes"]
    assert bullets(markdown(allow=("servings|tags",))) == [
        "- **Servings:** 2",
        "- **Tags:** dinner, quick",
    ]
    assert bullets(markdown(allow=("(?i)SERVINGS",))) == ["- **Servings:** 2"]


def test_an_empty_allowlist_or_a_catch_all_denylist_hides_everything():
    for text in [markdown(allow=()), markdown(deny=(".*",))]:
        assert bullets(text) == []
        assert text.startswith("## Ingredients")


def test_a_hidden_title_is_not_generated_but_a_heading_still_is():
    assert not markdown(deny=("title",)).startswith("# Pasta")
    recipe = parse("---\ntitle: Pasta\n---\n\n# Spaghetti\n\nBoil @water.")
    text = render_markdown(recipe, config=config(deny=("title",)))
    assert text.startswith("# Spaghetti\n")


def test_html_title_follows_the_visible_title():
    html = render_html(parse(FRONT_MATTER), config=config(deny=("title",)))
    assert "<title>Recipe</title>" in html
    heading = parse("---\ntitle: Pasta\n---\n\n# Spaghetti\n\nBoil @water.")
    assert "<title>Spaghetti</title>" in render_html(
        heading, config=config(deny=("title",))
    )
    assert "<title>Pasta</title>" in render_html(parse(FRONT_MATTER))


def test_the_page_language_does_not_depend_on_the_filter():
    html = render_html(parse(FRONT_MATTER), config=config(deny=("locale",)))
    assert '<html lang="de-DE">' in html
    assert "Locale" not in html


def test_labels_translate_keys():
    text = markdown(
        labels={
            "servings": "Portionen",
            "tags": "Schlagw\u00f6rter",
            "prep time": "Vorbereitung",
        }
    )
    assert bullets(text) == [
        "- **Source:** Grandma",
        "- **Portionen:** 2",
        "- **Vorbereitung:** 10 minutes",
        "- **Locale:** de_DE",
        "- **Schlagw\u00f6rter:** dinner, quick",
    ]


def test_any_key_can_be_translated_even_unknown_ones():
    source = "---\nmy_custom-key: x\n\u00dcber: y\nplain: z\n---\n\nBoil @water."
    text = render_markdown(
        parse(source),
        config=config(
            labels={"my_custom-key": "Eigenes", "\u00dcber": "About", "unused": "-"}
        ),
    )
    assert bullets(text) == ["- **Eigenes:** x", "- **About:** y", "- **Plain:** z"]


def test_labels_only_apply_to_visible_keys():
    text = markdown(
        allow=("servings",), labels={"tags": "Tags!", "servings": "Portionen"}
    )
    assert bullets(text) == ["- **Portionen:** 2"]


def test_the_terminal_view_uses_the_same_settings():
    buffer = io.StringIO()
    plain = Console(width=80, file=buffer, theme=THEME, color_system=None)
    print_recipe(
        parse(FRONT_MATTER),
        config=config(allow=("servings", "tags"), labels={"servings": "Portionen"}),
        console=plain,
    )
    text = buffer.getvalue()
    assert "Portionen: 2" in text and "Tags: dinner, quick" in text
    assert "Grandma" not in text


def test_loading_the_options(tmp_path):
    path = write_config(
        tmp_path,
        """\
metadata:
  allow: ["servings", 'time.*']
  deny:
    - source
  labels:
    servings: Portionen
    my own key: Mein Schl\u00fcssel
""",
    )
    assert load_config(path).metadata == MetadataConfig(
        allow=("servings", "time.*"),
        deny=("source",),
        labels={"servings": "Portionen", "my own key": "Mein Schl\u00fcssel"},
    )


def test_empty_values_and_partial_sections_keep_the_defaults(tmp_path):
    assert (
        load_config(write_config(tmp_path, "metadata:\n")).metadata == MetadataConfig()
    )
    only_deny = load_config(write_config(tmp_path, "metadata:\n  deny: [a]\n")).metadata
    assert only_deny == MetadataConfig(deny=("a",))
    nulls = load_config(
        write_config(tmp_path, "metadata:\n  deny:\n  labels:\n")
    ).metadata
    assert nulls == MetadataConfig()


def error_of(tmp_path, text):
    with pytest.raises(KaboaSyntaxError) as info:
        load_config(write_config(tmp_path, text))
    return info.value


@pytest.mark.parametrize(
    ("text", "message", "highlighted"),
    [
        ("metadata:\n  allow: servings\n", "expected a list", "servings"),
        ("metadata:\n  deny: {a: b}\n", "expected a list", "{a: b}"),
        ("metadata:\n  allow: [a, [b]]\n", "expected a string", "[b]"),
        ("metadata:\n  allow: ['(']\n", "invalid pattern", "'('"),
        ("metadata:\n  deny: ['*a']\n", "invalid pattern", "'*a'"),
        ("metadata:\n  labels: [a]\n", "expected a mapping", "[a]"),
        ("metadata:\n  labels:\n    a: [b]\n", "expected a string", "[b]"),
        ("metadata:\n  labels:\n    a:\n", "expected a string", ""),
        ("metadata:\n  alow: [a]\n", "unknown option `alow`", "alow"),
    ],
)
def test_invalid_options(tmp_path, text, message, highlighted):
    error = error_of(tmp_path, text)
    assert error.message == message
    assert error.source[slice(*error.span)].strip() == highlighted


def test_the_error_for_a_bad_pattern_explains_itself(tmp_path):
    error = error_of(tmp_path, "metadata:\n  allow: ['(']\n")
    assert error.label == "missing ), unterminated subpattern"
    assert error.help == "patterns are regular expressions that must match a whole key"
    assert error_of(tmp_path, "metadata:\n  alow: []\n").help == "did you mean `allow`?"


def test_the_options_work_end_to_end(tmp_path, monkeypatch, capsys):
    write_config(
        tmp_path,
        "metadata:\n  allow: [servings, source]\n  deny: [source]\n"
        "  labels:\n    servings: Portionen\n",
    )
    recipe = tmp_path / "r.kb"
    recipe.write_text(FRONT_MATTER)
    monkeypatch.setattr("sys.argv", ["kaboa", "compile", "-f", "md", str(recipe), "-"])
    kaboa.main()
    out = capsys.readouterr().out
    assert bullets(out) == ["- **Portionen:** 2"]
    assert "Grandma" not in out
