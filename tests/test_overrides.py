import io

import pytest
from rich.console import Console

from kaboa.errors import KaboaSyntaxError
from kaboa.parser import parse
from kaboa.render import render_html, render_markdown
from kaboa.terminal import THEME, print_recipe


def only(source):
    (step,) = parse(source).steps
    return step


def slice_of(step, span):
    return step.text[slice(*span)]


@pytest.mark.parametrize(
    ("source", "name", "text", "list_text"),
    [
        (
            "@{beetroot | {Pre-cooked sliced beetroot} = 500:g}",
            "beetroot",
            "Pre-cooked sliced beetroot",
            None,
        ),
        (
            "@{beetroot |- {Pre-cooked sliced beetroot} = 500:g}",
            "beetroot",
            None,
            "Pre-cooked sliced beetroot",
        ),
        (
            "@{beets |- {Pre-cooked sliced beetroot} | beetroot = 500:g}",
            "beets",
            "beetroot",
            "Pre-cooked sliced beetroot",
        ),
        (
            "@{beets | beetroot |- {Pre-cooked sliced beetroot} = 500:g}",
            "beets",
            "beetroot",
            "Pre-cooked sliced beetroot",
        ),
        ("@{a | the big x}", "a", "the big x", None),
        ("@{a|x}", "a", "x", None),
        ("@{a|-x}", "a", None, "x"),
        ("@{a  |   x   }", "a", "x", None),
        ("@{{a b} | {c d}}", "a b", "c d", None),
        ("@{{a b} | c d}", "a b", "c d", None),
        ("@{a | x\\|y}", "a", "x|y", None),
        ("@{a\\|b | x}", "a|b", "x", None),
        ("@{a\\=b | x}", "a=b", "x", None),
        ("@{a | {x|y}}", "a", "x|y", None),
        ("@{{a|b}}", "a|b", None, None),
        ("@{a | {x \\} y}}", "a", "x } y", None),
        ("@{**fresh** milk | *milk*}", "**fresh** milk", "*milk*", None),
    ],
)
def test_ingredient_overrides(source, name, text, list_text):
    (usage,) = only(f"Add {source}.").ingredients
    assert (usage.name, usage.text, usage.list_text) == (name, text, list_text)


@pytest.mark.parametrize(
    ("source", "name", "text", "list_text"),
    [
        (
            "#{{Gro\u00dfer Topf} | {gro\u00dfen Topf}}",
            "Gro\u00dfer Topf",
            "gro\u00dfen Topf",
            None,
        ),
        ("#{{Gro\u00dfer Topf} | Topf}", "Gro\u00dfer Topf", "Topf", None),
        ("#{pot |- Big pot}", "pot", None, "Big pot"),
        ("#{pot |- Big pot | the pot}", "pot", "the pot", "Big pot"),
    ],
)
def test_cookware_overrides(source, name, text, list_text):
    (usage,) = only(f"Use {source}.").cookware
    assert (usage.name, usage.text, usage.list_text) == (name, text, list_text)


def test_overrides_can_come_with_an_amount_and_keep_it():
    (usage,) = only("Add @{beets | beetroot = ~1/2:cup}.").ingredients
    assert usage.name == "beets" and usage.text == "beetroot"
    assert usage.amount is not None and usage.amount.approximate


def test_plain_elements_have_no_overrides():
    step = only("Add @flour and @{whole milk} to a #pot and #{big pan}.")
    for usage in (*step.ingredients, *step.cookware):
        assert (usage.text, usage.list_text, usage.list_at) == (None, None, None)


def test_the_element_span_and_the_list_span_cover_the_written_text():
    step = only("Add @{beets |- {Pre-cooked sliced beetroot} | beetroot = 500:g} now.")
    (usage,) = step.ingredients
    assert slice_of(step, usage.used_at).startswith("@{beets")
    assert slice_of(step, usage.used_at).endswith("500:g}")
    assert usage.list_at is not None
    assert slice_of(step, usage.list_at) == "|- {Pre-cooked sliced beetroot}"
    (cookware,) = only("Use #{pot |- Big pot | the pot}.").cookware
    assert cookware.list_at is not None


def test_a_pipe_in_the_amount_is_not_an_override():
    (usage,) = only("Add @{a = {x|y}}.").ingredients
    assert usage.text is None


@pytest.mark.parametrize(
    ("source", "message", "highlighted"),
    [
        ("@{a | }", "missing text after `|`", "|"),
        ("@{a |- }", "missing text after `|-`", "|-"),
        ("@{a |}", "missing text after `|`", "|"),
        ("@{a | {}}", "missing text after `|`", "|"),
        ("@{a |- {  }}", "missing text after `|-`", "|-"),
        ("@{a | | b}", "missing text after `|`", "|"),
        ("@{a | x |}", "missing text after `|`", "|"),
        ("@{a | = 2}", "missing text after `|`", "|"),
        ("@{| x}", "missing name", "|"),
        ("@{ |- x = 2}", "missing name", "|"),
        ("@{a | x | y}", "`|` is given twice", "| y"),
        ("@{a |- x |- y}", "`|-` is given twice", "|- y"),
        ("@{a | x |- y | z}", "`|` is given twice", "| z"),
        ("#{a | x | y}", "`|` is given twice", "| y"),
        ("#{a | x = 2}", "cookware cannot have an amount", "= 2"),
        ("@{a | x", "unclosed brace", "{"),
        ("@{a | x = 1 | y}", "invalid amount", " "),
    ],
)
def test_malformed_overrides(source, message, highlighted):
    with pytest.raises(KaboaSyntaxError) as info:
        parse(f"Add {source}.")
    error = info.value
    assert error.message == message
    assert error.source[slice(*error.span)] == highlighted


def test_overrides_work_on_hidden_declaration_lines():
    step = only("$! @{beets | beetroot} #{pot |- Big pot}")
    assert step.ingredients[0].text == "beetroot"
    assert step.cookware[0].list_text == "Big pot"


def test_list_overrides_after_the_declaration_are_an_error():
    source = "Add @{beets |- Beetroot}.\n\nStir @{beets |- Other}."
    with pytest.raises(KaboaSyntaxError) as info:
        parse(source, "r.kb")
    error = info.value
    assert error.message == "`|-` can only be used where ingredient `beets` is declared"
    assert error.source[slice(*error.span)] == "|- Other"
    assert error.label == "`beets` was already declared at line 1"
    assert error.help == "move the `|-` to the declaration, or remove it"


def test_a_list_override_after_a_declaration_without_one_is_an_error_too():
    for source in [
        "$! @beets\n\nStir @{Beets |- x}.",
        "Add @beets. Stir @{beets |- x}.",
        "Add @{beets | y}.\n\nStir @{beets |- x}.",
    ]:
        with pytest.raises(KaboaSyntaxError) as info:
            parse(source)
        assert info.value.source[slice(*info.value.span)] == "|- x"


def test_the_same_rule_holds_for_cookware():
    with pytest.raises(KaboaSyntaxError) as info:
        parse("$! #pot\n\nUse #{pot |- Big pot}.")
    error = info.value
    assert error.message == "`|-` can only be used where cookware `pot` is declared"
    assert error.label == "`pot` was already declared at line 1"


def test_the_earliest_misplaced_list_override_is_reported():
    with pytest.raises(KaboaSyntaxError) as info:
        parse("#{a}\n\n@{b}\n\n#{a |- y} @{b |- x}")
    assert info.value.source[slice(*info.value.span)] == "|- y"


def test_overrides_with_other_texts_are_fine_after_the_declaration():
    recipe = parse("Add @{beets |- Beetroot | beetroot}.\n\nStir @{beets | the beets}.")
    assert recipe.warnings == []


def test_the_error_renders():
    with pytest.raises(KaboaSyntaxError) as info:
        parse("Add @beets.\n\nStir @{beets |- x}.", "r.kb")
    assert info.value.render() == (
        "error: `|-` can only be used where ingredient `beets` is declared\n"
        " --> r.kb:3:14\n"
        "  |\n"
        "3 | Stir @{beets |- x}.\n"
        "  |              ^^^^ `beets` was already declared at line 1\n"
        "  |\n"
        "  = help: move the `|-` to the declaration, or remove it"
    )


def test_the_malformed_override_error_renders():
    with pytest.raises(KaboaSyntaxError) as info:
        parse("Add @{beets | }.", "r.kb")
    assert info.value.render() == (
        "error: missing text after `|`\n"
        " --> r.kb:1:13\n"
        "  |\n"
        "1 | Add @{beets | }.\n"
        "  |             ^ expected the text to show\n"
    ).rstrip("\n")


BEETROOT = "$! @{beetroot | {Pre-cooked sliced beetroot} = 500:g}\n\nAdd the @beetroot.\n\nStir the @beetroot."


def test_the_declarations_text_is_shown_everywhere_by_default():
    markdown = render_markdown(parse(BEETROOT))
    assert "| **Pre-cooked sliced beetroot** | 500 g | 1, 2 |" in markdown
    assert "1. Add the **Pre-cooked sliced beetroot**." in markdown
    assert "2. Stir the **Pre-cooked sliced beetroot**." in markdown


def test_a_list_override_alone_only_changes_the_list():
    markdown = render_markdown(
        parse("$! @{beets |- {Pre-cooked sliced beetroot} = 500:g}\n\nAdd the @beets.")
    )
    assert "| **Pre-cooked sliced beetroot** | 500 g | 1 |" in markdown
    assert "1. Add the **beets**." in markdown


def test_both_overrides_apply_where_they_belong():
    source = "$! @{beets |- {Pre-cooked sliced beetroot} | beetroot = 500:g}\n\nAdd the @beets."
    markdown = render_markdown(parse(source))
    assert "| **Pre-cooked sliced beetroot** | 500 g | 1 |" in markdown
    assert "1. Add the **beetroot**." in markdown
    assert "**beets**" not in markdown


def test_a_text_override_on_a_later_usage_only_changes_that_usage():
    source = (
        "$! #{{Gro\u00dfer Topf}}\n\n"
        "Die @Zwiebeln in einem #{{Gro\u00dfer Topf} | {gro\u00dfen Topf}} anschwitzen.\n\n"
        "Vorsicht: Beim Kochen wird der #{{Gro\u00dfer Topf} | Topf} hei\u00df!\n\n"
        "Danach den #{Gro\u00dfer Topf} abstellen."
    )
    markdown = render_markdown(parse(source))
    assert "| *Gro\u00dfer Topf* | 1, 2, 3 |" in markdown
    assert "1. Die **Zwiebeln** in einem *gro\u00dfen Topf* anschwitzen." in markdown
    assert "2. Vorsicht: Beim Kochen wird der *Topf* hei\u00df!" in markdown
    assert "3. Danach den *Gro\u00dfer Topf* abstellen." in markdown


def test_the_text_of_the_declaration_applies_to_the_following_usages_unless_overridden():
    source = "Add @{beets | beetroot}.\n\nStir @beets and @{beets | the beet}.\n\nServe @Beets."
    markdown = render_markdown(parse(source))
    assert "1. Add **beetroot**." in markdown
    assert "2. Stir **beetroot** and **the beet**." in markdown
    assert "3. Serve **beetroot**." in markdown
    assert "| **beetroot** |  | 1, 2, 3 |" in markdown


def test_a_text_override_on_a_later_usage_applies_to_that_usage_only():
    markdown = render_markdown(
        parse("Add @beets.\n\nStir @{beets | beetroot}.\n\nServe @beets.")
    )
    assert "1. Add **beets**." in markdown
    assert "2. Stir **beetroot**." in markdown
    assert "3. Serve **beets**." in markdown


def test_overrides_never_change_the_identity():
    recipe = parse("$! @{beets |- Beetroot | beetroot}\n\nAdd @beets and @{BEETS}.")
    assert list(recipe.ingredients) == ["beets"]
    assert recipe.ingredients["beets"].name == "beets"
    assert recipe.ingredients["beets"].list_name == "Beetroot"
    assert recipe.ingredients["beets"].text == "beetroot"


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("@{a |- l | t}", "l"),
        ("@{a |- l}", "l"),
        ("@{a | t}", "t"),
        ("@{a}", "a"),
        ("@{x y | t}", "t"),
    ],
)
def test_the_list_name_prefers_the_list_override_then_the_text_then_the_name(
    source, expected
):
    recipe = parse(f"Add {source}.")
    assert next(iter(recipe.ingredients.values())).list_name == expected


def test_cookware_follows_the_same_rules():
    source = (
        "$! #{pot |- Big pot}\n\nUse the #pot.\n\n$! #{pan | the pan}\n\nUse the #pan."
    )
    recipe = parse(source)
    markdown = render_markdown(recipe)
    assert "| *Big pot* | 1 |" in markdown
    assert "| *the pan* | 2 |" in markdown
    assert "1. Use the *pot*." in markdown
    assert "2. Use the *the pan*." in markdown


def test_headings_use_the_overrides_too():
    markdown = render_markdown(
        parse("$! @{beets | beetroot}\n\n## Prep the @beets\n\nStir @beets.")
    )
    assert "### Prep the **beetroot**" in markdown


def test_html_keeps_the_identity_and_shows_the_text():
    html = render_html(parse(BEETROOT))
    span = (
        '<span class="kaboa-ingredient" data-ingredient="beetroot">'
        "Pre-cooked sliced beetroot</span>"
    )
    assert html.count(span) == 3  # the list and both steps


def test_html_list_override_differs_from_the_text():
    html = render_html(parse("$! @{beets |- {List text} | {Text}}\n\nAdd @beets."))
    assert (
        '<td><span class="kaboa-ingredient" data-ingredient="beets">List text</span></td>'
    ) in html
    assert (
        '<li>Add <span class="kaboa-ingredient" data-ingredient="beets">Text</span>.</li>'
    ) in html.replace("\n", "").replace("<li><p>", "<li>").replace("</p></li>", "</li>")


def test_the_terminal_view_uses_the_overrides():
    buffer = io.StringIO()
    plain = Console(width=100, file=buffer, theme=THEME, color_system=None)
    print_recipe(parse("$! @{beets |- List text | Text}\n\nAdd @beets."), console=plain)
    text = buffer.getvalue()
    assert "List text" in text and "Add Text." in text


def test_results_can_have_overrides():
    recipe = parse(
        "Dice @onions. -> @{diced onions | onions, diced}\n\nFry @{diced onions}."
    )
    markdown = render_markdown(recipe)
    assert "1. Dice **onions**. \u2192 **onions, diced**" in markdown
    assert "2. Fry **onions, diced**." in markdown


def warnings_of(source):
    return [
        (w.message, w.source[slice(*w.span)])
        for w in parse(source).warnings
        if "hidden block but was already" in w.message
    ]


def test_a_hidden_usage_of_something_already_declared_is_a_warning():
    assert warnings_of("$! @a\n\nAdd @a.\n\n$! @a") == [
        ("ingredient `a` is used in a hidden block but was already declared", "@a")
    ]
    assert warnings_of("Add @a.\n\n$! @a") == [
        ("ingredient `a` is used in a hidden block but was already declared", "@a")
    ]
    assert warnings_of("$! #pot\n\nUse the #pot.\n\n$! #{Pot}") == [
        ("cookware `pot` is used in a hidden block but was already declared", "#{Pot}")
    ]


def test_every_redundant_hidden_usage_is_reported():
    assert [text for _, text in warnings_of("$! @a @a\n$! @{A}")] == ["@a", "@{A}"]


def test_hidden_declarations_and_visible_usages_are_fine():
    assert warnings_of("$! @a #p\n\nAdd @a in #p.") == []
    assert warnings_of("Add @a.\n\nAdd @a again.") == []
    assert warnings_of("$! @a\n\n$! @b\n\nAdd @a and @b.") == []


def test_a_hidden_usage_with_an_amount_is_not_useless():
    assert warnings_of("$! @{a = 100:g}\n$! @{a = 50:g}\n\nAdd @a.") == []
    assert warnings_of("$! @{a = 100:g}\n$! @{a =- 50:g}\n\nAdd @a.") == []


def test_a_hidden_usage_with_only_a_text_override_is_still_useless():
    assert [text for _, text in warnings_of("$! @a\n$! @{a | x}\n\nAdd @a.")] == [
        "@{a | x}"
    ]


def test_the_redundant_usage_warning_renders():
    (warning,) = [
        w
        for w in parse("Add @a.\n\n$! @a", "r.kb").warnings
        if "was already declared" in w.message
    ]
    assert warning.render() == (
        "warning: ingredient `a` is used in a hidden block but was already declared\n"
        " --> r.kb:3:4\n"
        "  |\n"
        "3 | $! @a\n"
        "  |    ^^ already declared at line 1\n"
        "  |\n"
        "  = help: remove it, or use it in a step"
    )


def test_a_redundant_hidden_usage_does_not_count_as_a_use():
    messages = [w.message for w in parse("$! @a\n$! @a").warnings]
    assert (
        "ingredient `a` is declared in a hidden block but never used outside of it"
        in messages
    )
    assert (
        "ingredient `a` is used in a hidden block but was already declared" in messages
    )


ROTE_BETE = "$! @{Rote_Bete |- {Gekochte Rote Bete} = 500:g}\n\nAdd the @Rote_Bete."


def test_the_simple_and_braced_forms_are_the_same_ingredient():
    recipe = parse(ROTE_BETE)
    assert list(recipe.ingredients) == ["rote_bete"]
    assert [u.step for u in recipe.ingredients["rote_bete"].usages] == [0, 1]
    assert recipe.warnings == []


def test_underscores_are_shown_as_written():
    markdown = render_markdown(parse(ROTE_BETE))
    assert "| **Gekochte Rote Bete** | 500 g | 1 |" in markdown
    assert "1. Add the **Rote_Bete**." in markdown
    plain = render_markdown(parse("Add @Rote_Bete and @{Rote_Bete}."))
    assert "| **Rote_Bete** |" in plain
    assert "1. Add **Rote_Bete** and **Rote_Bete**." in plain


def test_the_list_name_is_the_name_as_written_unless_overridden():
    assert parse("Add @Rote_Bete.").ingredients["rote_bete"].list_name == "Rote_Bete"
    assert parse("Add @{Rote_Bete}.").ingredients["rote_bete"].list_name == "Rote_Bete"
    assert parse("Add @{Rote_Bete | x}.").ingredients["rote_bete"].list_name == "x"
    assert parse("Use #Big_Pot.").cookware["big_pot"].list_name == "Big_Pot"


def test_a_name_with_spaces_is_another_identifier_than_one_with_underscores():
    recipe = parse("Add @Rote_Bete and @{Rote Bete}.")
    assert list(recipe.ingredients) == ["rote_bete", "rote bete"]


def test_cookware_is_shown_as_written_too():
    recipe = parse("$! #{Big_Pot |- {The big pot}}\n\nUse #Big_Pot.")
    assert list(recipe.cookware) == ["big_pot"]
    assert recipe.warnings == []
    markdown = render_markdown(recipe)
    assert "| *The big pot* | 1 |" in markdown
    assert "1. Use *Big_Pot*." in markdown


def test_html_shows_the_name_as_written():
    html = render_html(parse("Add @Rote_Bete."))
    assert (
        '<span class="kaboa-ingredient" data-ingredient="rote_bete">Rote_Bete</span>'
    ) in html


def test_warnings_name_the_identifier_as_written():
    (warning,) = parse("$! @Rote_Bete\n\nStir.").warnings
    assert warning.message == (
        "ingredient `Rote_Bete` is declared in a hidden block but never used outside of it"
    )
