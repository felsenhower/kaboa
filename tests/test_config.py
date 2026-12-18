import pytest

import kaboa
from kaboa.config import (
    Config,
    HtmlConfig,
    Labels,
    MarkdownConfig,
    find_config,
    load_config,
)
from kaboa.errors import KaboaSyntaxError
from kaboa.parser import parse
from kaboa.render import render_html, render_markdown

FULL = """\
labels:
  ingredients: Zutaten
  cookware: Kochgeschirr
  steps: Schritte
  ingredient: Zutat
  amount: Menge
  used_in: Schritt
  approximate: etwa
markdown:
  ingredient: "__{name}__"
  cookware: "_{name}_"
html:
  colors:
    ingredient: "#aa0000"
    cookware: rgb(0 0 200)
  css: |
    body {
      background: #fffaf0;
    }
"""

RECIPE = "Mix @{flour = ~1/2:cup} in a #bowl.\n"


def write(tmp_path, text, name="kaboa.yaml"):
    path = tmp_path / name
    path.write_text(text)
    return path


def error_of(tmp_path, text):
    with pytest.raises(KaboaSyntaxError) as info:
        load_config(write(tmp_path, text))
    return info.value


def test_defaults_for_empty_files(tmp_path):
    assert load_config(write(tmp_path, "")) == Config()
    assert load_config(write(tmp_path, "# nothing yet\n")) == Config()
    assert load_config(write(tmp_path, "labels:\nhtml:\n")) == Config()


def test_full_config(tmp_path):
    config = load_config(write(tmp_path, FULL))
    assert config == Config(
        labels=Labels(
            "Zutaten", "Kochgeschirr", "Schritte", "Zutat", "Menge", "Schritt", "etwa"
        ),
        markdown=MarkdownConfig("__{name}__", "_{name}_"),
        html=HtmlConfig(
            "#aa0000", "rgb(0 0 200)", "body {\n  background: #fffaf0;\n}\n"
        ),
    )


def test_partial_config_keeps_other_defaults(tmp_path):
    config = load_config(write(tmp_path, "labels:\n  steps: Schritte\n"))
    assert config.labels == Labels(steps="Schritte")
    assert config.html == HtmlConfig()


def test_find_config_walks_up(tmp_path):
    nested = tmp_path / "a" / "b"
    nested.mkdir(parents=True)
    assert find_config(nested) is None
    config = write(tmp_path, "")
    assert find_config(nested) == config
    closer = write(tmp_path / "a", "", name="kaboa.yaml")
    assert find_config(nested) == closer


@pytest.mark.parametrize(
    ("text", "message", "highlighted"),
    [
        ("htm:\n  css: x\n", "unknown option `htm`", "htm"),
        ("html:\n  colour: x\n", "unknown option `colour`", "colour"),
        ("html:\n  colors:\n    steps: red\n", "unknown option `steps`", "steps"),
        ("- a\n- b\n", "expected a mapping", "- a\n- b"),
        ("labels: Zutaten\n", "expected a mapping", "Zutaten"),
        ("labels:\n  steps: [a]\n", "expected a string", "[a]"),
        ("labels:\n  steps:\n", "expected a string", ""),
        ("markdown:\n  ingredient: bold\n", "invalid template", "bold"),
        ("html:\n  colors:\n    ingredient: red; x\n", "invalid color", "red; x"),
        ("html:\n  colors:\n    ingredient: url(x)\n", "invalid color", "url(x)"),
        ("html:\n  css: 'a</STYLE><script>'\n", "invalid css", "'a</STYLE><script>'"),
    ],
)
def test_invalid_config(tmp_path, text, message, highlighted):
    error = error_of(tmp_path, text)
    assert error.message == message
    assert error.source[slice(*error.span)].strip() == highlighted


def test_unknown_option_suggests_a_close_match(tmp_path):
    assert error_of(tmp_path, "colour: x\n").help.startswith("expected one of")
    assert error_of(tmp_path, "markdwn: x\n").help == "did you mean `markdown`?"


def test_invalid_yaml(tmp_path):
    error = error_of(tmp_path, "labels:\n  steps: a: b\n")
    assert error.message == "invalid YAML in configuration"
    assert error.path == str(tmp_path / "kaboa.yaml")


def test_config_error_render(tmp_path):
    error = error_of(tmp_path, "html:\n  colors:\n    ingredient: red; x\n")
    path = tmp_path / "kaboa.yaml"
    assert error.render() == (
        "error: invalid color\n"
        f" --> {path}:3:17\n"
        "  |\n"
        "3 |     ingredient: red; x\n"
        "  |                 ^^^^^^ not a CSS color\n"
        "  |\n"
        "  = help: use a color like `#9a6700`, `rebeccapurple` or `rgb(10 20 30)`"
    )


def test_markdown_uses_templates_and_labels(tmp_path):
    config = load_config(write(tmp_path, FULL))
    markdown = render_markdown(parse(RECIPE), config=config)
    assert "## Zutaten" in markdown and "## Kochgeschirr" in markdown
    assert "| Zutat | Menge | Schritt |" in markdown
    assert "| __flour__ | etwa 1/2 cup | 1 |" in markdown
    assert "| _bowl_ | 1 |" in markdown
    assert "1. Mix __flour__ in a _bowl_." in markdown
    assert markdown.count("## Schritte") == 1


def test_html_uses_colors_css_and_labels(tmp_path):
    config = load_config(write(tmp_path, FULL))
    html = render_html(parse(RECIPE), config=config)
    assert (
        ":root { --kaboa-ingredient: #aa0000; --kaboa-cookware: rgb(0 0 200); }" in html
    )
    assert "background: #fffaf0;" in html
    assert html.index("--kaboa-ingredient: #aa0000") < html.index(".kaboa-ingredient {")
    assert html.index(".kaboa-cookware {") < html.index("background: #fffaf0;")
    assert 'data-amount="etwa 1/2 cup"' in html
    assert "<h2>Zutaten</h2>" in html


def test_html_default_colors():
    html = render_html(parse(RECIPE))
    assert "--kaboa-ingredient: #9a6700; --kaboa-cookware: #0a7d6c;" in html


def run(monkeypatch, *args):
    monkeypatch.setattr("sys.argv", ["kaboa", *map(str, args)])
    kaboa.main()


def test_cli_finds_the_nearest_config(tmp_path, monkeypatch, capsys):
    write(tmp_path, "labels:\n  steps: Schritte\n")
    (tmp_path / "recipes").mkdir()
    recipe = write(tmp_path / "recipes", RECIPE, name="r.kaboa")
    run(monkeypatch, "compile", "-f", "md", recipe, "-")
    assert "## Schritte" in capsys.readouterr().out


def test_cli_config_option_overrides_discovery(tmp_path, monkeypatch, capsys):
    write(tmp_path, "labels:\n  steps: Schritte\n")
    other = write(tmp_path, "labels:\n  steps: Etapes\n", name="other.yaml")
    recipe = write(tmp_path, RECIPE, name="r.kaboa")
    run(monkeypatch, "compile", "-f", "md", recipe, "-", "--config", other)
    assert "## Etapes" in capsys.readouterr().out


def test_cli_without_config_uses_defaults(tmp_path, monkeypatch, capsys):
    recipe = write(tmp_path, RECIPE, name="r.kaboa")
    run(monkeypatch, "compile", "-f", "md", recipe, "-")
    assert "## Steps" in capsys.readouterr().out


def test_cli_reports_config_errors(tmp_path, monkeypatch, capsys):
    write(tmp_path, "htm: x\n")
    recipe = write(tmp_path, RECIPE, name="r.kaboa")
    with pytest.raises(SystemExit) as info:
        run(monkeypatch, "compile", recipe)
    assert info.value.code == 1
    captured = capsys.readouterr()
    assert "error: unknown option `htm`" in captured.err
    assert captured.out == ""
    assert not (tmp_path / "r.html").exists()


def test_cli_reports_unreadable_config(tmp_path, monkeypatch):
    recipe = write(tmp_path, RECIPE, name="r.kaboa")
    with pytest.raises(SystemExit) as info:
        run(monkeypatch, "compile", recipe, "-c", tmp_path / "missing.yaml")
    assert "cannot read" in str(info.value.code)
