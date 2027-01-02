from decimal import Decimal
from fractions import Fraction

import pytest

from kaboa.amounts import (
    Amount,
    Quantity,
    Range,
    format_amount,
    parse_amount,
    total,
)
from kaboa.parser import Heading, parse
from kaboa.render import render_html, render_markdown

D = Decimal


def amount(text, *, is_part=False):
    return parse_amount(text, is_part=is_part)


def test_total_sums_per_unit():
    assert total([amount("500:g"), amount("250:g")]) == [
        Amount(Quantity(D("750"), "g"), False)
    ]


def test_total_keeps_different_units_apart_in_order():
    assert total([amount("1:cup"), amount("2:tbsp"), amount("1:cup")]) == [
        Amount(Quantity(D("2"), "cup"), False),
        Amount(Quantity(D("2"), "tbsp"), False),
    ]


def test_total_adds_ranges_end_to_end():
    assert total([amount("1-2:tbsp"), amount("1:tbsp")]) == [
        Amount(Quantity(Range(D("2"), D("3")), "tbsp"), False)
    ]


def test_total_is_exact_for_decimals_and_mixed_with_fractions():
    assert total([amount("0.1"), amount("0.2")])[0].value == Quantity(D("0.3"))
    assert total([amount("1/2:cup"), amount("0.5:cup")])[0].value == Quantity(
        Fraction(1), "cup"
    )


def test_total_is_approximate_if_any_part_is():
    assert total([amount("~1:cup"), amount("1:cup")])[0].approximate


def test_total_ignores_parts_and_the_rest():
    assert total([amount("50:g", is_part=True), amount("", is_part=True)]) == []


def test_total_keeps_identical_texts_once():
    assert total([amount("{to taste}"), amount("{to taste}"), amount("1")]) == [
        amount("{to taste}"),
        amount("1"),
    ]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("500:g", "500 g"),
        ("2", "2"),
        (".5", "0.5"),
        ("0.10", "0.1"),
        ("100", "100"),
        ("1-2:tbsp", "1\u20132 tbsp"),
        ("~1/2:tsp", "ca. 1/2 tsp"),
        ("3/2:cup", "1 1/2 cup"),
        ("4/2", "2"),
        ("{to taste}", "to taste"),
        ("~{a pinch}", "ca. a pinch"),
        ("1:{heaped tbsp}", "1 heaped tbsp"),
    ],
)
def test_format_amount(text, expected):
    assert format_amount(amount(text)) == expected


def test_format_the_rest_is_empty():
    assert format_amount(amount("", is_part=True)) == ""


SAMPLE = """\
---
title: Hot Chocolate
servings: 2
tags: [drink, sweet]
source: {name: Grandma, url: "https://example.org/r"}
description: A *warm* drink.
---

$! @{milk = 500:ml}
$! #{small pot}

## Preparation

Pour the @milk into a #{small pot}.
$! @{dark chocolate = 200:g}
Break @{dark chocolate =- 50:g} into pieces.

## Cooking

Stir in @{cocoa powder = 1-2:{heaped tbsp}} and the @{dark chocolate =-}.
"""


def test_markdown_layout():
    assert (
        render_markdown(parse(SAMPLE))
        == """\
# Hot Chocolate

A *warm* drink.

- **Source:** [Grandma](https://example.org/r)
- **Servings:** 2
- **Tags:** drink, sweet

## Ingredients

| Ingredient | Amount | Steps |
| --- | --- | --- |
| **milk** | 500 ml | 1 |
| **dark chocolate** | 200 g | 1, 2 |
| **cocoa powder** | 1\u20132 heaped tbsp | 2 |

## Cookware

| Cookware | Steps |
| --- | --- |
| *small pot* | 1 |

## Steps

### Preparation

1. Pour the **milk** into a *small pot*.
   Break **dark chocolate** into pieces.

### Cooking

2. Stir in **cocoa powder** and the **dark chocolate**.
"""
    )


def test_markdown_always_has_a_steps_heading_that_the_recipes_headings_nest_under():
    assert render_markdown(parse("Mix @a.")).endswith("## Steps\n\n1. Mix **a**.\n")
    markdown = render_markdown(parse("## Prep\n\nMix @a."))
    assert markdown.endswith("## Steps\n\n### Prep\n\n1. Mix **a**.\n")


@pytest.mark.parametrize(
    ("heading", "expected"),
    [
        ("## Two", "### Two"),
        ("### Three ###", "#### Three"),
        ("#### Four", "##### Four"),
        ("##### Five", "###### Five"),
        ("###### Six", "###### Six"),
        ("Setext two\n----------", "### Setext two"),
        ("<h2>Html two</h2>", "### Html two"),
        ("<h6>Html six</h6>", "###### Html six"),
        ("##", "###"),
        ("## Cook the @eggs", "### Cook the **eggs**"),
    ],
)
def test_headings_below_the_title_move_one_level_down(heading, expected):
    markdown = render_markdown(parse(f"# Title\n\n{heading}\n\nStir."))
    assert markdown.startswith("# Title\n")
    assert f"## Steps\n\n{expected}\n\n1. Stir." in markdown


def test_the_title_and_extra_level_one_headings_keep_their_level():
    markdown = render_markdown(parse("# One\n\nA.\n\n# Two\n\nB."))
    assert markdown.startswith("# One\n")
    assert "\n\n# Two\n\n" in markdown


def test_html_headings_below_the_title_are_shifted_too():
    html = render_html(parse("# Title\n\n## Prep\n\nStir."))
    assert "<h1>Title</h1>" in html
    assert "<h2>Steps</h2>" in html
    assert "<h3>Prep</h3>" in html


def test_markdown_has_no_empty_sections():
    assert render_markdown(parse("Stir.")) == "## Steps\n\n1. Stir.\n"


def test_markdown_skips_comments_when_numbering_steps_and_rendering_text():
    recipe = parse("Mix.\n\n<!-- Note.\n\nMore notes. -->\n\nBa<!-- 1\n\n2 -->ke.")
    assert render_markdown(recipe) == "## Steps\n\n1. Mix.\n\n2. Bake.\n"


def test_markdown_removes_hidden_lines_without_splitting_the_step():
    markdown = render_markdown(parse("Add @a.\n  $! @b\nStir @b."))
    assert markdown.endswith("1. Add **a**.\n   Stir **b**.\n")


def test_markdown_indents_continuation_lines_of_long_numbers():
    steps = "\n\n".join(f"Step {i}\nmore" for i in range(1, 11))
    assert render_markdown(parse(steps)).endswith("10. Step 10\n    more\n")


def test_markdown_escapes_pipes_in_table_cells():
    markdown = render_markdown(parse("Add @{a\\|b = {x|y}}."))
    assert "| **a\\|b** | x\\|y | 1 |" in markdown


@pytest.mark.parametrize(
    ("source", "title"),
    [
        ("---\ntitle: Pasta\n---\n\nBoil @water.", "Pasta"),
        ("# Pasta\n\nBoil @water.", "Pasta"),
        ("Pasta\n=====\n\nBoil @water.", "Pasta"),
        ("<h1>Pasta</h1>\n\nBoil @water.", "Pasta"),
        ("<H1 class='x'>\n  Pasta\n</H1>\n\nBoil @water.", "Pasta"),
    ],
)
def test_title_is_shown_once(source, title):
    recipe = parse(source)
    assert recipe.title == title
    assert recipe.warnings == []
    markdown = render_markdown(recipe)
    assert markdown.startswith(f"# {title}\n")
    assert markdown.count(title) == 1


def test_no_title():
    assert parse("Boil @water.").title is None
    assert not render_markdown(parse("Boil @water.")).startswith("#  ")


def test_the_heading_wins_over_the_front_matter_title_without_a_warning():
    recipe = parse("---\ntitle: Pasta\n---\n\n# Spaghetti\n\nBoil @water.")
    assert recipe.metadata["title"] == "Pasta"
    assert recipe.title == "Spaghetti"
    assert recipe.warnings == []
    markdown = render_markdown(recipe)
    assert markdown.startswith("# Spaghetti\n")
    assert "Pasta" not in markdown
    assert "<title>Spaghetti</title>" in render_html(recipe)


def test_an_empty_heading_falls_back_to_the_front_matter_title():
    recipe = parse("---\ntitle: Pasta\n---\n\n#\n\nBoil @water.")
    assert recipe.title == "Pasta"
    assert render_markdown(recipe).startswith("# Pasta\n")


def test_more_than_one_level_one_heading_is_a_warning():
    recipe = parse("# One\n\nA @a.\n\n# Two\n\nB @b.\n\n<h1>Three</h1>")
    assert recipe.title == "One"
    assert [(w.message, w.source[slice(*w.span)]) for w in recipe.warnings] == [
        ("there is more than one level 1 heading", "# Two"),
        ("there is more than one level 1 heading", "<h1>Three</h1>"),
    ]
    markdown = render_markdown(recipe)
    assert markdown.startswith("# One\n")
    assert "# Two\n\n2. B **b**." in markdown
    assert "# Three" in markdown


def test_html_headings_are_written_with_hashes_and_keep_elements():
    markdown = render_markdown(parse("<h2>Cook the <em>@eggs</em></h2>\n\nBoil @eggs."))
    assert "### Cook the <em>**eggs**</em>\n\n1. Boil **eggs**." in markdown
    assert "<h2>" not in markdown


def test_the_warning_for_extra_headings_renders():
    (warning,) = parse("# One\n\nA.\n\n# Two", "r.kaboa").warnings
    assert warning.render() == (
        "warning: there is more than one level 1 heading\n"
        " --> r.kaboa:5:1\n"
        "  |\n"
        "5 | # Two\n"
        "  | ^^^^^ only the first level 1 heading is the recipe title\n"
        "  |\n"
        "  = help: use a level 2 heading for sections"
    )


@pytest.mark.parametrize(
    ("block", "kind", "heading"),
    [
        ("<h1>Title</h1>", "heading", Heading(1, "Title")),
        ("<h3 id='a'>A &amp; <b>B</b></h3>", "heading", Heading(3, "A & B")),
        ("<h2>\n Multi\n line\n</h2>", "heading", Heading(2, "Multi line")),
        ("<h1>Title</h1> and text", "step", None),
        ("<h7>No</h7>", "step", None),
        ("<h1>Open", "step", None),
    ],
)
def test_html_heading_kinds(block, kind, heading):
    (step,) = parse(block).steps
    assert (step.kind, step.heading) == (kind, heading)


def test_only_the_first_level_one_heading_is_the_title():
    markdown = render_markdown(parse("# One\n\nA @a.\n\n# Two\n\nB @b."))
    assert markdown.startswith("# One\n")
    assert "# Two\n\n2. B **b**." in markdown


@pytest.mark.parametrize(
    ("block", "kind", "heading"),
    [
        ("# Title", "heading", Heading(1, "Title")),
        ("### Deep ###", "heading", Heading(3, "Deep")),
        ("##", "heading", Heading(2, "")),
        ("Title\n=====", "heading", Heading(1, "Title")),
        ("Title\n-----", "heading", Heading(2, "Title")),
        ("#pot is cookware", "step", None),
        ("####### too deep", "step", None),
        ("#nospace", "step", None),
        ("Just text.", "step", None),
        ("$! @a", "declaration", None),
        ("$! @a\n$! #b", "declaration", None),
    ],
)
def test_block_kinds(block, kind, heading):
    (step,) = parse(block).steps
    assert (step.kind, step.heading) == (kind, heading)


def test_hidden_lines_do_not_make_a_heading_a_step():
    (step,) = parse("$! @a\n## Prep").steps
    assert step.kind == "heading"


def test_html_page_structure():
    html = render_html(parse(SAMPLE))
    assert html.startswith("<!doctype html>\n<html>")
    assert "<title>Hot Chocolate</title>" in html
    for name in ["header", "metadata", "ingredients-list", "cookware-list", "steps"]:
        assert f'<section class="kaboa-{name}">' in html
    assert html.count("<section") == html.count("</section>") == 5
    assert "<table>" in html and "<ol" in html


def test_html_elements_are_spans_with_data_attributes():
    html = render_html(parse(SAMPLE))
    assert '<span class="kaboa-ingredient" data-ingredient="milk">milk</span>' in html
    assert (
        '<span class="kaboa-cookware" data-cookware="small pot">small pot</span>'
        in html
    )
    assert (
        '<span class="kaboa-ingredient" data-ingredient="dark chocolate" '
        'data-part="true" data-amount="50 g">dark chocolate</span>'
    ) in html
    assert (
        '<span class="kaboa-ingredient" data-ingredient="cocoa powder" '
        'data-amount="1\u20132 heaped tbsp">cocoa powder</span>'
    ) in html


def test_html_keeps_markdown_inside_names_and_escapes_attributes():
    html = render_html(parse('Add @{**fresh** "milk" = {say "hi" & <b>}}.'))
    assert (
        '<li><p>Add <span class="kaboa-ingredient" data-ingredient="**fresh** &quot;milk&quot;" '
        'data-amount="say &quot;hi&quot; &amp; &lt;b&gt;"><strong>fresh</strong> '
        "&quot;milk&quot;</span>.</p></li>"
    ) in html.replace("\n", "")


def test_html_language_and_title_escaping():
    html = render_html(parse("---\ntitle: A <b> & C\nlocale: de_DE\n---\n\nMix @a."))
    assert '<html lang="de-DE">' in html
    assert "<title>A &lt;b&gt; &amp; C</title>" in html


def test_html_has_no_empty_sections():
    html = render_html(parse("Stir."))
    assert 'class="kaboa-steps"' in html
    assert "kaboa-ingredients-list" not in html.split("</style>")[1]


def steps_html(text):
    html = render_html(parse(text))
    return html[html.index('<section class="kaboa-steps">') :]


def test_a_lone_step_between_headings_is_a_paragraph():
    html = steps_html("## Prep\n\nMix @flour.\n\n## Bake\n\nBake it.\n\nServe it.")
    assert "<li>\n<p>Mix " in html
    assert html.count("<p>") == 3
    assert "<li>Mix" not in html


def test_a_step_is_not_wrapped_twice():
    html = steps_html("Mix @flour.\n\nBake it.")
    assert "<p><p>" not in html and html.count("<p>") == 2
    assert html == steps_html("Mix @flour.\n\nBake it.\n\n")


def test_only_the_bare_text_of_a_step_is_wrapped():
    html = steps_html("## A\n\nDo:\n   - x\n   - y\n\n## B\n\n<div>raw</div>")
    assert "<li>\n<p>Do:</p>\n<ul>\n<li>x</li>\n<li>y</li>\n</ul>\n</li>" in html
    assert "<li>\n<div>raw</div>\n</li>" in html
    assert "<p>x</p>" not in html


def test_other_html_is_left_alone():
    html = render_html(parse("---\ntitle: T\n---\n\nMix @a.\n\nBake it."))
    assert html == render_html(parse("---\ntitle: T\n---\n\nMix @a.\n\nBake it."))
    # Without a lone step nothing is rewritten, so the markup stays as comrak wrote it.
    assert "<li>\n<p>Mix" in html
