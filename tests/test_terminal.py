import io

import pytest
from rich.console import Console

import kaboa
from kaboa.parser import parse
from kaboa.terminal import THEME, _Markdown, print_recipe

RECIPE = """\
---
title: Hot Chocolate
servings: 2
---

Pour the @milk into a #{small pot}.

Add @{**fresh** cocoa powder = 1-2:{heaped tbsp}} to it.
"""


def console(buffer=None, **options):
    return Console(
        width=80,
        file=buffer or io.StringIO(),
        theme=THEME,
        force_terminal=True,
        color_system="standard",
        **options,
    )


def styled_text(markdown):
    """Map each rendered piece of text to its style."""
    segments = console().render(_Markdown(markdown), console().options)
    return {segment.text: segment.style for segment in segments if segment.text.strip()}


def test_kaboa_spans_become_styled_tokens():
    markup = 'a <span class="kaboa-ingredient" data-ingredient="x">b</span> c'
    inline = _Markdown(markup).parsed[1]
    assert inline.children is not None
    assert [
        (t.type, t.tag, t.nesting) for t in inline.children if t.type != "text"
    ] == [
        ("kaboa-ingredient_open", "kaboa-ingredient", 1),
        ("kaboa-ingredient_close", "kaboa-ingredient", -1),
    ]


def test_ingredients_and_cookware_get_their_own_colors():
    styles = styled_text(
        'Pour <span class="kaboa-ingredient" data-ingredient="milk">milk</span> into a '
        '<span class="kaboa-cookware" data-cookware="pot">pot</span>.'
    )
    assert styles["milk"].color.name == "yellow" and styles["milk"].bold
    assert styles["pot"].color.name == "green" and styles["pot"].bold
    assert styles["Pour "].color is None


def test_markdown_inside_an_element_keeps_both_styles():
    styles = styled_text(
        '<span class="kaboa-ingredient">**fresh** milk</span> and *plain*'
    )
    assert styles["fresh"].color.name == "yellow"
    assert styles[" milk"].color.name == "yellow"
    assert styles["plain"].color is None and styles["plain"].italic


def test_other_spans_are_left_alone():
    styles = styled_text(
        'a <span class="other">b</span> <span class="kaboa-cookware">c</span>'
    )
    assert styles["a b "].color is None
    assert styles["c"].color.name == "green"


def test_unrelated_closing_spans_do_not_end_kaboa_elements_early():
    styles = styled_text(
        '<span class="kaboa-ingredient">a <span class="x">b</span> c</span> d'
    )
    assert styles["a "].color.name == "yellow"
    assert styles["b"].color.name == "yellow"
    assert styles[" c"].color.name == "yellow"
    (after,) = [style for text, style in styles.items() if text.strip() == "d"]
    assert after.color is None


def test_elements_in_table_cells_are_styled():
    styles = styled_text(
        '| a | b |\n| - | - |\n| <span class="kaboa-ingredient">milk</span> | 1 |\n'
    )
    assert styles["milk"].color.name == "yellow"


def render(recipe, **options):
    buffer = io.StringIO()
    print_recipe(recipe, console=console(buffer, **options))
    return buffer.getvalue()


def test_headings_are_left_justified():
    buffer = io.StringIO()
    plain = Console(width=80, file=buffer, theme=THEME, color_system=None)
    print_recipe(parse(RECIPE + "\n## Notes\n\nStir."), console=plain)
    lines = buffer.getvalue().splitlines()
    for heading in ["Hot Chocolate", "Ingredients", "Cookware", "Steps", "Notes"]:
        assert any(line.startswith(heading) for line in lines), heading


def test_pretty_output_has_all_sections_and_no_markup():
    buffer = io.StringIO()
    plain = Console(width=80, file=buffer, theme=THEME, color_system=None)
    print_recipe(parse(RECIPE), console=plain)
    text = buffer.getvalue()
    for expected in [
        "Hot Chocolate",
        "Servings: 2",
        "Ingredients",
        "milk",
        "fresh cocoa powder",
        "1\u20132 heaped tbsp",
        "Cookware",
        "small pot",
        "Steps",
        "Pour the milk into a small pot.",
    ]:
        assert expected in text
    assert "<span" not in text and "**" not in text and "kaboa-" not in text


def test_pretty_output_is_colored_on_terminals():
    assert "\x1b[1;33mmilk\x1b[0m" in render(parse(RECIPE))
    assert "\x1b[1;32msmall pot\x1b[0m" in render(parse(RECIPE))


def run(monkeypatch, *args):
    monkeypatch.setattr("sys.argv", ["kaboa", *map(str, args)])
    kaboa.main()


def test_show_is_pretty_by_default(tmp_path, monkeypatch, capsys):
    path = tmp_path / "r.kaboa"
    path.write_text(RECIPE)
    run(monkeypatch, "show", path)
    out = capsys.readouterr().out
    assert "Hot Chocolate" in out and "{" not in out


@pytest.mark.parametrize("flag", [["--pretty"], []])
def test_show_pretty_flag(tmp_path, monkeypatch, capsys, flag):
    path = tmp_path / "r.kaboa"
    path.write_text(RECIPE)
    run(monkeypatch, "show", path, *flag)
    assert "Ingredients" in capsys.readouterr().out


def test_show_json_flag(tmp_path, monkeypatch, capsys):
    import json

    path = tmp_path / "r.kaboa"
    path.write_text(RECIPE)
    run(monkeypatch, "show", path, "--json")
    assert json.loads(capsys.readouterr().out)["metadata"]["title"] == "Hot Chocolate"


def test_show_json_and_pretty_are_exclusive(tmp_path, monkeypatch, capsys):
    path = tmp_path / "r.kaboa"
    path.write_text(RECIPE)
    with pytest.raises(SystemExit) as info:
        run(monkeypatch, "show", path, "--json", "--pretty")
    assert info.value.code == 2
    assert "not allowed with" in capsys.readouterr().err


def test_show_pretty_uses_the_config_labels(tmp_path, monkeypatch, capsys):
    (tmp_path / "kaboa.yaml").write_text("labels:\n  ingredients: Zutaten\n")
    path = tmp_path / "r.kaboa"
    path.write_text(RECIPE)
    run(monkeypatch, "show", path)
    assert "Zutaten" in capsys.readouterr().out
