import json
import sys
from decimal import Decimal
from fractions import Fraction

import pytest

import kaboa
from kaboa.amounts import Amount, Quantity, Range, Text
from kaboa.errors import KaboaSyntaxError
from kaboa.parser import parse

D = Decimal

INSTANT_COFFEE = """\
---
title: Instant Coffee
amount: 1
---

Put @instant_coffee into a cup.

Put @water into #kettle and turn it on. Wait until boiling.

Pour the boiling water over the @instant_coffee.
"""


def names(elements):
    return [e.name for e in elements]


def test_frontmatter():
    recipe = parse(INSTANT_COFFEE)
    assert recipe.metadata == {"title": "Instant Coffee", "amount": 1}


def test_no_frontmatter():
    recipe = parse("Add @salt.")
    assert recipe.metadata == {}
    assert len(recipe.steps) == 1


def test_html_comments_do_not_create_steps_or_usages():
    source = "Mix.\n\n<!-- @salt -> @dough\n\n$! #pot @{ -->\n\nBake."
    recipe = parse(source)
    assert [s.text for s in recipe.steps] == ["Mix.", "Bake."]
    assert not recipe.ingredients and not recipe.cookware
    assert not recipe.warnings


def test_inline_comment_keeps_source_spans():
    source = "---\ntitle: '<!-- YAML -->'\n---\nMix <!-- @egg\n\n#pan -->@flour."
    recipe = parse(source)
    assert recipe.metadata["title"] == "<!-- YAML -->"
    (step,) = recipe.steps
    (flour,) = step.ingredients
    assert not step.cookware
    assert step.text == source[step.start :]
    start, end = flour.used_at
    assert source[step.start + start : step.start + end] == "@flour"


def test_diagnostic_after_multiline_comment_uses_original_source():
    source = "Mix <!-- @{\n\nnow --> in #{pot = 2}."
    with pytest.raises(KaboaSyntaxError) as info:
        parse(source, "soup.kaboa")
    assert info.value.source == source
    assert source[slice(*info.value.span)] == "= 2"
    assert "soup.kaboa:3:18" in info.value.render()


def test_comment_inside_heading_is_not_part_of_title():
    recipe = parse("# Hot <!-- #pot -->Chocolate\n\nStir.")
    assert recipe.title == "Hot Chocolate"
    assert not recipe.cookware


def test_steps():
    recipe = parse(INSTANT_COFFEE)
    assert [names(s.ingredients) for s in recipe.steps] == [
        ["instant_coffee"],
        ["water"],
        ["instant_coffee"],
    ]
    assert [names(s.cookware) for s in recipe.steps] == [[], ["kettle"], []]


def test_spans():
    step = parse(INSTANT_COFFEE).steps[1]
    (water,) = step.ingredients
    (kettle,) = step.cookware
    assert step.text[slice(*water.used_at)] == "@water"
    assert step.text[slice(*kettle.used_at)] == "#kettle"


@pytest.mark.parametrize(
    ("source", "name"),
    [
        ("@{strawberry puree}", "strawberry puree"),
        ("@{eggs = 2}", "eggs"),
        ("@{flour = 500:g}", "flour"),
        ("@{sugar = 1-2:tbsp}", "sugar"),
        ("@{water = ~1:cup}", "water"),
        ("@{cheese =- 50:g}", "cheese"),
        ("@{cheese =-50:g}", "cheese"),
        ("@{cheese =-}", "cheese"),
        ("@{{blue cheese} =- 50:g}", "blue cheese"),
        ("@{half-and-half = 1:cup}", "half-and-half"),
        ("@{{strawberry puree} = 500:g}", "strawberry puree"),
        ("@{salt = 1:{heaped tbsp}}", "salt"),
        ("@{**freshly** roasted coffee}", "**freshly** roasted coffee"),
        ("@{a \\{ b \\}}", "a { b }"),
        ("@{{a {b {c}}}}", "a {b {c}}"),
        ("@{x = {a {b {c}}}}", "x"),
        ("@{x = 1:{d {e}}}", "x"),
    ],
)
def test_braced_ingredients(source, name):
    step = parse(f"Add {source} now.").steps[0]
    (ingredient,) = step.ingredients
    assert ingredient.name == name
    assert step.text[slice(*ingredient.used_at)] == source


def test_braced_cookware():
    step = parse("Use a #{large pot} and #{{big pan}}.").steps[0]
    assert names(step.cookware) == ["large pot", "big pan"]
    assert [step.text[slice(*c.used_at)] for c in step.cookware] == [
        "#{large pot}",
        "#{{big pan}}",
    ]


def test_simple_ingredient_stops_at_punctuation():
    step = parse("Add @salt, @pepper.").steps[0]
    assert names(step.ingredients) == ["salt", "pepper"]


@pytest.mark.parametrize(
    ("source", "message", "highlighted"),
    [
        ("@{unclosed", "unclosed brace", "{"),
        ("@{a {b} c", "unclosed brace", "{"),
        ("@{a \\}", "unclosed brace", "{"),
        ("#{pot", "unclosed brace", "{"),
        ("@{}", "missing name", "@{}"),
        ("@{  }", "missing name", "@{  }"),
        ("@{{}}", "missing name", "@{{}}"),
        ("@{ = 2}", "missing name", "="),
        ("#{pot = 2}", "cookware cannot have an amount", "= 2"),
        ("#{pot =- 2}", "cookware cannot have an amount", "=- 2"),
        ("@{ =- 2}", "missing name", "="),
        ("#{pot = {2 {x}} }", "cookware cannot have an amount", "= {2 {x}}"),
        ("@water}", "unmatched closing brace", "}"),
        ("@{water}}", "unmatched closing brace", "}"),
        ("#pot}", "unmatched closing brace", "}"),
    ],
)
def test_malformed_raises(source, message, highlighted):
    with pytest.raises(KaboaSyntaxError) as info:
        parse(f"Add {source}")
    error = info.value
    assert error.message == message
    assert error.source[slice(*error.span)] == highlighted


def test_error_location_accounts_for_frontmatter_and_steps():
    source = "---\ntitle: x\n---\n\nFine @salt.\n\nBad #{pot = 2}\n"
    with pytest.raises(KaboaSyntaxError) as info:
        parse(source, "pot.kaboa")
    assert info.value.render() == (
        "error: cookware cannot have an amount\n"
        " --> pot.kaboa:7:11\n"
        "  |\n"
        "7 | Bad #{pot = 2}\n"
        "  |           ^^^ remove this amount\n"
        "  |\n"
        "  = help: only ingredients can have amounts"
    )


def test_error_render_color():
    with pytest.raises(KaboaSyntaxError) as info:
        parse("Add @{oops")
    rendered = info.value.render(color=True)
    assert "\x1b[1;31merror\x1b[0m" in rendered
    assert "\x1b[1;31m^ this brace is never closed\x1b[0m" in rendered


def test_empty_frontmatter():
    recipe = parse("---\n---\nAdd @salt.")
    assert recipe.metadata == {}
    assert names(recipe.steps[0].ingredients) == ["salt"]


@pytest.mark.parametrize(
    ("source", "message", "highlighted"),
    [
        ("---\ntitle: x\n\nAdd @salt.", "unclosed front matter", "---"),
        ("---x\ntitle: x\n---\n", "invalid front matter delimiter", "---x"),
        ("---\ntitle: a: b\n---\n", "invalid YAML in front matter", ":"),
        ("---\n\tfoo: 1\n---\n", "invalid YAML in front matter", "\t"),
        ("---\ntitle: [oops\n---\n", "invalid YAML in front matter", "s"),
        ("---\n- a\n- b\n---\n", "front matter must be a mapping", "- a\n- b"),
        ("---\njust text\n---\n", "front matter must be a mapping", "just text"),
    ],
)
def test_malformed_frontmatter_raises(source, message, highlighted):
    with pytest.raises(KaboaSyntaxError) as info:
        parse(source)
    error = info.value
    assert error.message == message
    assert error.source[slice(*error.span)] == highlighted


def test_frontmatter_error_render():
    with pytest.raises(KaboaSyntaxError) as info:
        parse("---\ntitle: a: b\n---\n", "r.kaboa")
    assert info.value.render() == (
        "error: invalid YAML in front matter\n"
        " --> r.kaboa:2:9\n"
        "  |\n"
        "2 | title: a: b\n"
        "  |         ^ mapping values are not allowed here"
    )


def test_declaration_line_is_hidden():
    recipe = parse("$! @{cheese = 150:g} #pot\n\nMelt the @cheese in the #pot.")
    declaration, step = recipe.steps
    assert declaration.hidden == [(0, len(declaration.text))]
    assert names(declaration.ingredients) == ["cheese"]
    assert names(declaration.cookware) == ["pot"]
    assert step.hidden == []


def test_hidden_runs_until_line_break():
    step = parse("Add salt.\n  $! @salt\nStir well.").steps[0]
    assert [step.text[slice(*h)] for h in step.hidden] == ["$! @salt"]
    assert names(step.ingredients) == ["salt"]


def test_multiple_hidden_lines_in_one_step():
    step = parse("$! @a\n$!   @b #c  \nMix.").steps[0]
    assert [step.text[slice(*h)] for h in step.hidden] == ["$! @a", "$!   @b #c  "]
    assert names(step.ingredients) == ["a", "b"]


def test_empty_declaration():
    assert parse("$!").steps[0].hidden == [(0, 2)]


@pytest.mark.parametrize(
    ("source", "amount"),
    [
        ("@salt", None),
        ("@{salt}", None),
        ("@{flour = 500:g}", Amount(Quantity(D("500"), "g"), False)),
        ("@{eggs = 2}", Amount(Quantity(D("2")), False)),
        ("@{x = 5.5}", Amount(Quantity(D("5.5")), False)),
        ("@{x = .5}", Amount(Quantity(D("0.5")), False)),
        ("@{x = 0.10}", Amount(Quantity(D("0.10")), False)),
        ("@{x = 1/2}", Amount(Quantity(Fraction(1, 2)), False)),
        ("@{x = 1/2:cup}", Amount(Quantity(Fraction(1, 2), "cup"), False)),
        ("@{x = 3/2}", Amount(Quantity(Fraction(3, 2)), False)),
        (
            "@{x = 1/4-1/2:cup}",
            Amount(Quantity(Range(Fraction(1, 4), Fraction(1, 2)), "cup"), False),
        ),
        ("@{x = 1/2-1}", Amount(Quantity(Range(Fraction(1, 2), D("1"))), False)),
        ("@{x = ~1/2}", Amount(Quantity(Fraction(1, 2)), False, True)),
        ("@{{strawberry puree} = 500:g}", Amount(Quantity(D("500"), "g"), False)),
        ("@{salt = 1:{heaped tbsp}}", Amount(Quantity(D("1"), "heaped tbsp"), False)),
        ("@{sugar = 1-2:tbsp}", Amount(Quantity(Range(D("1"), D("2")), "tbsp"), False)),
        (
            "@{x = 1.5-2.5:{big spoons}}",
            Amount(Quantity(Range(D("1.5"), D("2.5")), "big spoons"), False),
        ),
        ("@{x = 2-2}", Amount(Quantity(Range(D("2"), D("2"))), False)),
        ("@{water = ~1:cup}", Amount(Quantity(D("1"), "cup"), False, True)),
        ("@{x = ~ 1-2}", Amount(Quantity(Range(D("1"), D("2"))), False, True)),
        ("@{salt = {to taste}}", Amount(Text("to taste"), False)),
        ("@{salt = ~{a pinch}}", Amount(Text("a pinch"), False, True)),
        ("@{salt = {a \\{ b}}", Amount(Text("a { b"), False)),
        ("@{cheese =- 50:g}", Amount(Quantity(D("50"), "g"), True)),
        ("@{cheese =- {a bit}}", Amount(Text("a bit"), True)),
        ("@{cheese =-}", Amount(None, True)),
    ],
)
def test_amounts(source, amount):
    (usage,) = parse(f"Add {source}.").steps[0].ingredients
    assert usage.amount == amount


@pytest.mark.parametrize(
    ("source", "message", "highlighted"),
    [
        ("@{x = a pinch}", "invalid amount", "a"),
        ("@{x = 500g}", "invalid amount", "g"),
        ("@{x = 5.}", "invalid amount", "."),
        ("@{x = 1-}", "invalid amount", "-"),
        ("@{x = 1/}", "invalid amount", "/"),
        ("@{x = 1/2.5}", "invalid amount", "."),
        ("@{x = 1/0}", "division by zero", "1/0"),
        ("@{x = 1/2-1/4}", "invalid range", "1/2-1/4"),
        ("@{x = 1:}", "invalid amount", ":"),
        ("@{x = 1e5}", "invalid amount", "e"),
        ("@{x = 1 -2}", "invalid amount", " "),
        ("@{x = ~}", "invalid amount", "~"),
        ("@{x =- ~}", "invalid amount", "~"),
        ("@{x = 3-1:g}", "invalid range", "3-1"),
        ("@{x = {}}", "empty amount text", "{}"),
        ("@{x = 1:{}}", "empty unit", "{}"),
    ],
)
def test_invalid_amounts_raise(source, message, highlighted):
    with pytest.raises(KaboaSyntaxError) as info:
        parse(f"Add {source}.")
    error = info.value
    assert error.message == message
    assert error.source[slice(*error.span)] == highlighted


def test_invalid_amount_render():
    with pytest.raises(KaboaSyntaxError) as info:
        parse("Fine.\n\nAdd @{flour = 500g}.", "r.kaboa")
    assert info.value.render() == (
        "error: invalid amount\n"
        " --> r.kaboa:3:18\n"
        "  |\n"
        "3 | Add @{flour = 500g}.\n"
        "  |                  ^ unexpected `g`\n"
        "  |\n"
        "  = help: separate the unit from the number with `:`, as in `500:g`"
    )


@pytest.mark.parametrize("source", ["@{flour =}", "@{flour = }"])
def test_missing_amount_raises(source):
    with pytest.raises(KaboaSyntaxError) as info:
        parse(f"Add {source}")
    error = info.value
    assert error.message == "missing amount"
    assert error.source[slice(*error.span)] == "="


def test_recipe_ingredients():
    recipe = parse(INSTANT_COFFEE)
    assert list(recipe.ingredients) == ["instant_coffee", "water"]
    coffee = recipe.ingredients["instant_coffee"]
    assert [u.step for u in coffee.usages] == [0, 2]
    assert coffee.declared_at.step == 0
    step = recipe.steps[0]
    assert step.text[slice(*coffee.declared_at.usage.used_at)] == "@instant_coffee"


def test_first_usage_is_the_declaration_even_when_hidden():
    recipe = parse(
        "$! @{cheese = 150:g}\n\nSprinkle @{cheese =- 50:g}.\n\nMelt @cheese."
    )
    cheese = recipe.ingredients["cheese"]
    assert cheese.declared_at.step == 0
    assert [u.usage.amount for u in cheese.usages] == [
        Amount(Quantity(D("150"), "g"), False),
        Amount(Quantity(D("50"), "g"), True),
        None,
    ]


def test_ingredient_identity_ignores_case_and_spacing():
    recipe = parse("Add @Water and @{water} and @{  WATER }.")
    assert list(recipe.ingredients) == ["water"]
    assert recipe.ingredients["water"].name == "Water"
    assert len(recipe.ingredients["water"].usages) == 3


def test_recipe_cookware():
    recipe = parse(
        "$! #{small pot}\n\nHeat in a #{Small Pot}. Then use a #pan.\n\nClean the #pan."
    )
    assert list(recipe.cookware) == ["small pot", "pan"]
    pot = recipe.cookware["small pot"]
    assert pot.name == "small pot"
    assert [u.step for u in pot.usages] == [0, 1]
    assert pot.declared_at.step == 0
    assert recipe.steps[0].text[slice(*pot.declared_at.usage.used_at)] == "#{small pot}"
    pan = recipe.cookware["pan"]
    assert [u.step for u in pan.usages] == [1, 2]
    assert pan.declared_at.step == 1


def test_cookware_and_ingredients_are_tracked_separately():
    recipe = parse("Add @pot to the #pot.")
    assert list(recipe.ingredients) == ["pot"]
    assert list(recipe.cookware) == ["pot"]


def test_escaped_dollar_bang_is_literal():
    step = parse("\\$! @salt").steps[0]
    assert step.hidden == []


@pytest.mark.parametrize(
    "source", ["Add salt $! @salt", "Costs 5$! @salt", "Stir.\nThen $! @a"]
)
def test_mid_line_dollar_bang_raises(source):
    with pytest.raises(KaboaSyntaxError) as info:
        parse(source)
    error = info.value
    assert error.message == "misplaced declaration marker"
    assert error.source[slice(*error.span)] == "$!"


@pytest.mark.parametrize(
    ("source", "message", "highlighted"),
    [
        ("$! add some @flour", "unexpected text in declaration", "add some"),
        ("$! @flour, @water", "unexpected text in declaration", ","),
        ("$! @flour and", "unexpected text in declaration", "and"),
        ("$! @flour@water", "unexpected text in declaration", "@water"),
        ("$! @ flour", "unexpected text in declaration", "@ flour"),
        ("$! @a $! @b", "unexpected text in declaration", "$!"),
        ("$! @{unclosed\nnext line}", "unclosed brace", "{"),
        ("$! @{x = 1}}", "unmatched closing brace", "}"),
        ("$! #{pot = 2}", "cookware cannot have an amount", "= 2"),
    ],
)
def test_invalid_declaration_raises(source, message, highlighted):
    with pytest.raises(KaboaSyntaxError) as info:
        parse(source)
    error = info.value
    assert error.message == message
    assert error.source[slice(*error.span)] == highlighted


def test_declaration_error_render():
    with pytest.raises(KaboaSyntaxError) as info:
        parse("Fine.\n\n$! @flour and @water", "r.kaboa")
    assert info.value.render() == (
        "error: unexpected text in declaration\n"
        " --> r.kaboa:3:11\n"
        "  |\n"
        "3 | $! @flour and @water\n"
        "  |           ^^^ only ingredients and cookware may follow `$!`\n"
        "  |\n"
        "  = help: the rest of the line is not rendered; move this text to another line"
    )


def test_escaped_sigil_is_not_an_element():
    step = parse("A literal \\@{ and \\#pot.").steps[0]
    assert step.ingredients == []
    assert step.cookware == []


def test_no_nested_elements_inside_braces():
    step = parse("Add @{a #b} here.").steps[0]
    assert names(step.ingredients) == ["a #b"]
    assert step.cookware == []


def test_ignores_email_and_entities():
    step = parse("Mail me@example.com &#39;quoted&#39; #1").steps[0]
    assert step.ingredients == []
    assert step.cookware == []


def highlighted(warning):
    return warning.source[slice(*warning.span)]


def test_warning_for_ingredient_only_declared_in_hidden_block():
    recipe = parse("$! @cheese\n\nAdd salt.")
    (warning,) = recipe.warnings
    assert warning.severity == "warning"
    assert warning.message == (
        "ingredient `cheese` is declared in a hidden block but never used outside of it"
    )
    assert highlighted(warning) == "@cheese"


def test_warning_for_cookware_only_declared_in_hidden_block():
    (warning,) = parse("$! #{small pot}\n\nAdd salt.").warnings
    assert warning.severity == "warning"
    assert warning.message == (
        "cookware `small pot` is declared in a hidden block but never used outside of it"
    )
    assert highlighted(warning) == "#{small pot}"


def test_warning_highlights_the_whole_declaration():
    (warning,) = parse("$! @{cheese = 150:g}").warnings
    assert highlighted(warning) == "@{cheese = 150:g}"


@pytest.mark.parametrize(
    "source",
    [
        "$! @cheese\n\nMelt @cheese.",
        "$! @cheese\nMelt @cheese.",
        "Add @salt.",
        "$! #pot\n\nUse the #pot.",
        "$! #pot\nUse the #pot.",
        "$! #{big pot}\n\nUse the #{Big Pot}.",
        "$! @cheese\n\nMelt @{Cheese = 1}.",
    ],
)
def test_no_warning_when_used_outside_hidden_block(source):
    assert parse(source).warnings == []


def test_one_warning_per_element_even_if_repeated_in_hidden_blocks():
    recipe = parse("$! @a @a #b #b\n\n$! @a #b")
    never_used = [w.message for w in recipe.warnings if "never used" in w.message]
    assert never_used == [
        "ingredient `a` is declared in a hidden block but never used outside of it",
        "cookware `b` is declared in a hidden block but never used outside of it",
    ]


def test_ingredients_and_cookware_share_names_independently():
    recipe = parse("$! @pot #pot\n\nAdd @pot.")
    assert [highlighted(w) for w in recipe.warnings] == ["#pot"]


def test_all_warnings_are_collected_in_source_order():
    recipe = parse("$! #z @b @a\n\n$! @c\n\nAdd @a.")
    assert [highlighted(w) for w in recipe.warnings] == ["#z", "@b", "@c"]


def test_warning_render():
    (warning,) = parse("Fine.\n\n$! @{cheese = 150:g}", "r.kaboa").warnings
    assert warning.render() == (
        "warning: ingredient `cheese` is declared in a hidden block but never used outside of it\n"
        " --> r.kaboa:3:4\n"
        "  |\n"
        "3 | $! @{cheese = 150:g}\n"
        "  |    ^^^^^^^^^^^^^^^^^ only used in hidden declarations\n"
        "  |\n"
        "  = help: use it in a visible step, or remove the declaration"
    )
    rendered = warning.render(color=True)
    assert "\x1b[1;33mwarning\x1b[0m" in rendered
    assert (
        "\x1b[1;33m^^^^^^^^^^^^^^^^^ only used in hidden declarations\x1b[0m"
        in rendered
    )


def test_cli_prints_warnings_to_stderr_but_not_into_the_json(
    tmp_path, monkeypatch, capsys
):
    path = tmp_path / "r.kaboa"
    path.write_text("$! @cheese\n\nAdd salt.")
    monkeypatch.setattr(sys, "argv", ["kaboa", "show", "--json", str(path)])
    kaboa.main()
    captured = capsys.readouterr()
    assert "warning: ingredient `cheese` is declared in a hidden block" in captured.err
    assert "warnings" not in json.loads(captured.out)


def unit_warnings(source):
    return [(w.message, highlighted(w)) for w in parse(source).warnings]


def test_warning_for_unit_differing_in_punctuation():
    assert unit_warnings("Add @{a = 1:tbsp} and @{b = 2:tbsp.}.") == [
        ("unit `tbsp.` is very similar to `tbsp`", "tbsp.")
    ]


def test_warning_for_unit_differing_in_whitespace_highlights_the_braces():
    assert unit_warnings("Add @{a = 1:{heaped tbsp}} and @{b = 2:{heapedtbsp}}.") == [
        ("unit `heapedtbsp` is very similar to `heaped tbsp`", "{heapedtbsp}")
    ]


@pytest.mark.parametrize(
    "source",
    [
        "Add @{a = 1:tbsp} and @{b = 1:tsp}.",
        "Add @{a = 1:g} and @{b = 1:mg}.",
        "Add @{a = 1:g} and @{b = 2:g}.",
        "Add @{a = 1:T} and @{b = 1:t}.",
        "Add @{a = 1:%} and @{b = 1:\N{PER MILLE SIGN}}.",
        "Add @{a = 1:tbsp} and @{b = {to taste}} and @{c = 3} and @salt.",
    ],
)
def test_no_unit_warning_for_different_units(source):
    assert parse(source).warnings == []


def test_unit_warning_targets_the_less_common_spelling():
    source = "Add @{a = 1:tbsp.}, @{b = 1:tbsp}, @{c = 1:tbsp}, @{d = 1:tbsp.}, @{e = 1:tbsp}."
    assert unit_warnings(source) == [
        ("unit `tbsp.` is very similar to `tbsp`", "tbsp."),
        ("unit `tbsp.` is very similar to `tbsp`", "tbsp."),
    ]


def test_unit_warning_prefers_the_first_spelling_on_a_tie():
    assert unit_warnings("Add @{a = 1:tbsp.} and @{b = 1:tbsp}.") == [
        ("unit `tbsp` is very similar to `tbsp.`", "tbsp")
    ]


def test_unit_warning_spans_steps_and_hidden_blocks():
    warnings = parse(
        "$! @{a = 1:g.}\n\nAdd @{b = 2:g} and @{c = 1-2:g}.\n\nAdd @a."
    ).warnings
    (warning,) = warnings
    assert warning.message == "unit `g.` is very similar to `g`"
    assert warning.source[slice(*warning.span)] == "g."


def test_unit_warning_render():
    (warning,) = parse("Add @{a = 1:tbsp}.\n\nAdd @{b = 2:tbsp.}.", "r.kaboa").warnings
    assert warning.render() == (
        "warning: unit `tbsp.` is very similar to `tbsp`\n"
        " --> r.kaboa:3:13\n"
        "  |\n"
        "3 | Add @{b = 2:tbsp.}.\n"
        "  |             ^^^^^ possibly a typo\n"
        "  |\n"
        "  = help: `tbsp` is written at line 1; use one spelling"
    )


def test_warnings_are_sorted_by_position():
    recipe = parse("$! @cheese\n\nAdd @{a = 1:g} and @{b = 1:g.}.")
    assert [w.message for w in recipe.warnings] == [
        "ingredient `cheese` is declared in a hidden block but never used outside of it",
        "unit `g.` is very similar to `g`",
    ]
