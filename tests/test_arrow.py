import io
from decimal import Decimal

import pytest
from rich.console import Console

from kaboa.amounts import Amount, Quantity
from kaboa.errors import KaboaSyntaxError
from kaboa.lsp import semantic_tokens
from kaboa.parser import parse
from kaboa.render import render_html, render_markdown
from kaboa.terminal import THEME, print_recipe


def names(usages, *, produced=None):
    return [u.name for u in usages if produced is None or u.produced == produced]


def test_ingredients_after_the_arrow_are_produced():
    (step,) = parse("Dice the @onions. -> @{diced onions}").steps
    assert names(step.ingredients, produced=False) == ["onions"]
    assert names(step.ingredients, produced=True) == ["diced onions"]
    assert step.arrow is not None
    assert step.text[slice(*step.arrow)] == "->"


@pytest.mark.parametrize(
    "source",
    [
        "Dice @a. -> @b @{c d}",
        "Dice @a. ->@b @{c d}",
        "Dice @a. ->   @b\t@{c d}  ",
        "Dice @a. ->\n@b\n@{c d}\n",
        "Dice @a. ->\n  @b @{c d}",
    ],
)
def test_several_results_and_any_whitespace(source):
    (step,) = parse(source).steps
    assert names(step.ingredients, produced=True) == ["b", "c d"]


def test_the_arrow_may_come_in_the_middle_of_a_multi_line_step():
    (step,) = parse("Dice @a\nand stir. -> @b\n").steps
    assert names(step.ingredients, produced=True) == ["b"]


def test_results_can_have_amounts():
    (step,) = parse("Reduce @a. -> @{sauce = 300:g}").steps
    assert step.ingredients[1].amount == Amount(Quantity(Decimal(300), "g"), False)
    assert step.ingredients[1].produced


@pytest.mark.parametrize(
    "source",
    [
        "Go \\-> there.",
        "Go \\->@a",
        "<!-- note --> and @a",
        "a --> b",
    ],
)
def test_escaped_arrows_and_html_comments_are_not_arrows(source):
    (step,) = parse(source).steps
    assert step.arrow is None
    assert all(not u.produced for u in step.ingredients)


def test_an_arrow_inside_an_element_is_not_an_arrow():
    (step,) = parse("Add @{a -> b}.").steps
    assert step.arrow is None
    assert names(step.ingredients) == ["a -> b"]


def test_hidden_lines_around_the_arrow_are_ignored():
    (step,) = parse("$! @c\nDice @a. -> @b\n$! @d").steps
    assert names(step.ingredients, produced=True) == ["b"]
    assert names(step.ingredients, produced=False) == ["c", "a", "d"]


@pytest.mark.parametrize(
    ("source", "message", "highlighted"),
    [
        ("Dice. -> then stir", "unexpected text after `->`", "then"),
        ("Dice. -> @a and @b", "unexpected text after `->`", "and"),
        ("Dice. -> @a, @b", "unexpected text after `->`", ","),
        ("Dice. -> @a.", "unexpected text after `->`", "."),
        ("Dice. -> @a -> @b", "unexpected text after `->`", "->"),
        ("Dice. -> @a\nthen more", "unexpected text after `->`", "then"),
        ("Dice. -> #pot", "unexpected cookware after `->`", "#pot"),
        ("Dice. -> @a #{big pot}", "unexpected cookware after `->`", "#{big pot}"),
        ("Dice. ->", "missing result after `->`", "->"),
        ("Dice. ->  \n", "missing result after `->`", "->"),
        ("Dice. -> @{}", "missing name", "@{}"),
    ],
)
def test_only_ingredients_may_follow_the_arrow(source, message, highlighted):
    with pytest.raises(KaboaSyntaxError) as info:
        parse(source)
    error = info.value
    assert error.message == message
    assert error.source[slice(*error.span)] == highlighted


def test_arrow_error_render():
    with pytest.raises(KaboaSyntaxError) as info:
        parse("Fine.\n\nDice. -> then stir", "r.kaboa")
    assert info.value.render() == (
        "error: unexpected text after `->`\n"
        " --> r.kaboa:3:10\n"
        "  |\n"
        "3 | Dice. -> then stir\n"
        "  |          ^^^^ only ingredients may follow `->`\n"
        "  |\n"
        "  = help: write `\\->` for a literal arrow"
    )


def test_an_arrow_on_a_declaration_line_is_still_unexpected_text():
    with pytest.raises(KaboaSyntaxError) as info:
        parse("$! @a -> @b")
    assert info.value.message == "unexpected text in declaration"


PREP = "Dice the @onions. -> @{diced onions}\n\nFry the @{diced onions}."


def test_results_are_declared_by_the_arrow_and_tracked_across_steps():
    recipe = parse(PREP)
    diced = recipe.ingredients["diced onions"]
    assert diced.is_intermediate
    assert diced.declared_at.step == 0 and diced.declared_at.usage.produced
    assert [u.step for u in diced.usages] == [0, 1]
    assert not recipe.ingredients["onions"].is_intermediate
    assert recipe.warnings == []


def test_a_result_is_matched_by_its_identifier_not_its_display_text():
    recipe = parse("Dice @a. -> @diced_onions\n\nFry @{Diced_Onions}.")
    assert list(recipe.ingredients) == ["a", "diced_onions"]
    assert recipe.warnings == []
    other = parse("Dice @a. -> @diced_onions\n\nFry @{diced onions}.")
    assert list(other.ingredients) == ["a", "diced_onions", "diced onions"]


def test_a_result_that_is_never_used_is_a_warning():
    (warning,) = parse("Dice the @onions. -> @{diced onions}").warnings
    assert warning.severity == "warning"
    assert warning.message == "intermediate result `diced onions` is never used"
    assert warning.source[slice(*warning.span)] == "@{diced onions}"
    assert warning.label == "produced here but not used in any step"
    assert warning.help == "use it in a step, or remove it after the `->`"


def test_one_warning_per_unused_result_even_if_produced_twice():
    recipe = parse("Dice @a. -> @x\n\nChop @b. -> @x @y")
    assert [(w.message, w.source[slice(*w.span)]) for w in recipe.warnings] == [
        ("intermediate result `x` is never used", "@x"),
        ("intermediate result `y` is never used", "@y"),
    ]


def test_a_hidden_use_does_not_count():
    recipe = parse("Dice @a. -> @x\n\nFry.\n$! @x")
    assert [w.message for w in recipe.warnings] == [
        "intermediate result `x` is never used",
        "ingredient `x` is used in a hidden block but was already declared",
    ]


def test_a_result_used_in_any_step_is_fine():
    assert parse("Fry @x.\n\nDice @a. -> @x").warnings == []
    assert parse("Dice @a. -> @x\n\nFry @x.").warnings == []
    assert parse("Dice @a and keep @x. -> @x").warnings == []


def test_results_do_not_trigger_the_hidden_declaration_warning():
    recipe = parse("Dice @a. -> @x\n\nFry @x.")
    assert recipe.warnings == []


def test_the_warning_renders():
    (warning,) = parse("Fine.\n\nDice @a. -> @x", "r.kaboa").warnings
    assert warning.render() == (
        "warning: intermediate result `x` is never used\n"
        " --> r.kaboa:3:13\n"
        "  |\n"
        "3 | Dice @a. -> @x\n"
        "  |             ^^ produced here but not used in any step\n"
        "  |\n"
        "  = help: use it in a step, or remove it after the `->`"
    )


def test_markdown_shows_an_arrow_and_leaves_results_out_of_the_ingredient_table():
    markdown = render_markdown(parse(PREP))
    assert "1. Dice the **onions**. \u2192 **diced onions**" in markdown
    assert "2. Fry the **diced onions**." in markdown
    assert "| **onions** |" in markdown
    assert "| **diced onions** |" not in markdown
    assert "->" not in markdown


def test_there_is_no_ingredient_table_if_everything_is_made_along_the_way():
    markdown = render_markdown(parse("Mix. -> @x\n\nBake @x."))
    assert "## Ingredients" not in markdown


def test_escaped_arrows_stay_text():
    markdown = render_markdown(parse("Go \\-> there."))
    assert "1. Go \\-> there." in markdown
    assert "-&gt; there" in render_html(parse("Go \\-> there."))


def test_a_result_that_is_also_bought_stays_in_the_ingredient_table():
    recipe = parse("Add @{flour = 100:g}.\n\nMix. -> @{flour = 500:g}\n\nBake @flour.")
    assert not recipe.ingredients["flour"].is_intermediate
    markdown = render_markdown(recipe)
    assert "| **flour** | 100 g | 1, 3 |" in markdown


def test_html_marks_produced_elements_and_shows_the_arrow():
    html = render_html(parse(PREP))
    assert (
        '<span class="kaboa-ingredient" data-ingredient="diced onions" '
        'data-produced="true">diced onions</span>'
    ) in html
    assert html.count("data-produced") == 1
    assert "\u2192" in html and "-&gt;" not in html


def test_the_terminal_view_shows_the_arrow():
    buffer = io.StringIO()
    plain = Console(width=80, file=buffer, theme=THEME, color_system=None)
    print_recipe(parse(PREP), console=plain)
    assert "Dice the onions. \u2192 diced onions" in buffer.getvalue()


def decode(data):
    tokens, line, character = [], 0, 0
    for i in range(0, len(data), 5):
        delta_line, delta_character, length, token_type, modifiers = data[i : i + 5]
        line += delta_line
        character = character + delta_character if delta_line == 0 else delta_character
        tokens.append((line, character, length, token_type, modifiers))
    return tokens


def test_the_arrow_is_a_keyword_token():
    ingredient, keyword, declaration = 0, 2, 1
    tokens = decode(semantic_tokens("Dice @a. -> @b\n\nUse @b."))
    assert tokens == [
        (0, 5, 2, ingredient, declaration),
        (0, 9, 2, keyword, 0),
        (0, 12, 2, ingredient, declaration),
        (2, 4, 2, ingredient, 0),
    ]
