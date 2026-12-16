from kaboa.parser import parse

INSTANT_COFFEE = """\
---
title: Instant Coffee
amount: 1
---

Put @instant_coffee into a cup.

Put @water into #kettle and turn it on. Wait until boiling.

Pour the boiling water over the @instant_coffee.
"""


def test_frontmatter():
    recipe = parse(INSTANT_COFFEE)
    assert recipe.metadata == {"title": "Instant Coffee", "amount": 1}


def test_no_frontmatter():
    recipe = parse("Add @salt.")
    assert recipe.metadata == {}
    assert len(recipe.steps) == 1


def test_steps():
    recipe = parse(INSTANT_COFFEE)
    assert [s.ingredients for s in recipe.steps] == [
        ["instant coffee"],
        ["water"],
        ["instant coffee"],
    ]
    assert [s.cookware for s in recipe.steps] == [[], ["kettle"], []]


def test_braced_names():
    step = parse("Add @{strawberry puree = 500:g} to a #{large pot}.").steps[0]
    assert step.ingredients == ["strawberry puree"]
    assert step.cookware == ["large pot"]


def test_ignores_email_and_entities():
    step = parse("Mail me@example.com &#39;quoted&#39; #1").steps[0]
    assert step.ingredients == []
    assert step.cookware == []
