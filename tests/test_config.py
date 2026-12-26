import pytest

import kaboa
from kaboa.config import (
    Config,
    HtmlConfig,
    Labels,
    MarkdownConfig,
    dump_config,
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
  css: |
    body {
      background: #fffaf0;
    }
  extra-css: "p { margin: 0; }"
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
            css="body {\n  background: #fffaf0;\n}\n", extra_css="p { margin: 0; }"
        ),
    )


def test_partial_config_keeps_other_defaults(tmp_path):
    config = load_config(write(tmp_path, "labels:\n  steps: Schritte\n"))
    assert config.labels == Labels(steps="Schritte")
    assert config.html == HtmlConfig()


def test_numbers_are_strings_too(tmp_path):
    config = load_config(write(tmp_path, "labels:\n  amount: 5\n"))
    assert config.labels.amount == "5"


def test_the_dumped_config_is_a_config_file(tmp_path):
    assert dump_config(Config()).startswith("labels:\n  ingredients: Ingredients\n")
    assert "!!python" not in dump_config(Config())
    config = load_config(write(tmp_path, FULL))
    assert load_config(write(tmp_path, dump_config(config), "dumped.yaml")) == config


def test_cli_config_prints_the_configuration(tmp_path, monkeypatch, capsys):
    path = write(tmp_path, "labels:\n  steps: Schritte\n")
    run(monkeypatch, "config", "-c", path)
    shown = capsys.readouterr().out
    assert "  steps: Schritte\n" in shown
    assert load_config(write(tmp_path, shown, "shown.yaml")).labels.steps == "Schritte"
    run(monkeypatch, "config", "--default")
    assert capsys.readouterr().out == dump_config(Config())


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
        ("html:\n  css-file: x\n", "unknown option `css-file`", "css-file"),
        ("- a\n- b\n", "expected a mapping", "- a\n- b"),
        ("labels: Zutaten\n", "expected a mapping", "Zutaten"),
        ("labels:\n  steps: [a]\n", "expected a string", "[a]"),
        ("labels:\n  steps:\n", "expected a string", ""),
        ("markdown:\n  ingredient: bold\n", "invalid template", "bold"),
        ("html:\n  extra-css: [a]\n", "expected a string", "[a]"),
        ("html:\n  css-files: style.css\n", "expected a list", "style.css"),
        ("html:\n  extra-css-files: [[a]]\n", "expected a string", "[a]"),
        ("html:\n  extra-css: 'a</style>'\n", "invalid css", "'a</style>'"),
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
    error = error_of(tmp_path, "markdown:\n  ingredient: bold\n")
    path = tmp_path / "kaboa.yaml"
    assert error.render() == (
        "error: invalid template\n"
        f" --> {path}:2:15\n"
        "  |\n"
        "2 |   ingredient: bold\n"
        "  |               ^^^^ the template must contain `{name}`\n"
        "  |\n"
        "  = help: `{name}` is replaced by the element's text, e.g. `**{name}**`"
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


def stylesheet(tmp_path, text):
    return load_config(write(tmp_path, text)).html


def test_the_default_stylesheet_is_kept_without_css_options(tmp_path):
    html = stylesheet(tmp_path, "html:\n")
    assert html.css is None and html.extra_css == ""
    assert ".kaboa-ingredient {" in render_html(parse(RECIPE))


def test_css_replaces_the_default_stylesheet(tmp_path):
    config = load_config(write(tmp_path, "html:\n  css: 'p { color: red; }'\n"))
    page = render_html(parse(RECIPE), config=config)
    assert "<style>\np { color: red; }\n</style>" in page
    assert ".kaboa-ingredient {" not in page
    # An empty stylesheet is a stylesheet too.
    empty = load_config(write(tmp_path, "html:\n  css: ''\n"))
    assert "<style>\n\n</style>" in render_html(parse(RECIPE), config=empty)


def test_extra_css_is_added_to_the_default_stylesheet(tmp_path):
    config = load_config(write(tmp_path, "html:\n  extra-css: 'p { color: red; }'\n"))
    page = render_html(parse(RECIPE), config=config)
    assert ".kaboa-ingredient {" in page
    assert page.count("p { color: red; }") == 1
    assert "p { color: red; }\n</style>" in page


def test_css_files_are_relative_to_the_config_file(tmp_path, monkeypatch):
    (tmp_path / "styles").mkdir()
    (tmp_path / "styles" / "a.css").write_text("a { top: 0; }\n")
    config_path = write(tmp_path, "html:\n  css-files: [styles/a.css]\n")
    html = load_config(config_path).html
    assert html.css == "a { top: 0; }\n"
    assert html.css_files == () and html.extra_css_files == ()
    # Not relative to the working directory.
    monkeypatch.chdir(tmp_path.parent)
    assert load_config(config_path.relative_to(tmp_path.parent)).html == html


def test_the_css_options_can_be_combined_in_a_fixed_order(tmp_path):
    for name in "abcd":
        (tmp_path / f"{name}.css").write_text(f"/* {name} */")
    html = stylesheet(
        tmp_path,
        "html:\n"
        "  extra-css-files: [d.css]\n"
        "  css-files: [b.css, c.css]\n"
        "  extra-css: '/* extra */'\n"
        "  css: '/* css */'\n",
    )
    assert html.css == "/* css */\n/* b */\n/* c */"
    assert html.extra_css == "/* extra */\n/* d */"
    page = render_html(parse(RECIPE), config=Config(html=html))
    assert "/* css */\n/* b */\n/* c */\n/* extra */\n/* d */\n</style>" in page


def test_css_files_replace_the_default_stylesheet_too(tmp_path):
    (tmp_path / "a.css").write_text("/* a */")
    html = stylesheet(tmp_path, "html:\n  css-files: [a.css]\n")
    assert html.css == "/* a */"
    # `extra-css-files` alone only adds.
    html = stylesheet(tmp_path, "html:\n  extra-css-files: [a.css]\n")
    assert html.css is None and html.extra_css == "/* a */"


def test_a_missing_css_file_is_reported_at_its_path(tmp_path):
    (tmp_path / "a.css").write_text("")
    error = error_of(tmp_path, "html:\n  extra-css-files: [a.css, nope.css]\n")
    assert error.message == "cannot read stylesheet"
    assert error.label == "No such file or directory"
    assert error.help == "paths are relative to the configuration file"
    assert error.source[slice(*error.span)] == "nope.css"


def test_a_css_file_cannot_end_the_stylesheet(tmp_path):
    (tmp_path / "bad.css").write_text("a {}\n</STYLE><script>")
    error = error_of(tmp_path, "html:\n  css-files: [bad.css]\n")
    assert error.message == "invalid css"
    assert error.source[slice(*error.span)] == "bad.css"


def test_the_dashed_options_are_dumped_and_read_back(tmp_path):
    shown = dump_config(Config())
    assert "extra-css: ''\n  css-files: []\n  extra-css-files: []\n" in shown
    config = load_config(write(tmp_path, FULL))
    assert load_config(write(tmp_path, dump_config(config), "again.yaml")) == config
