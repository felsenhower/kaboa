from kaboa_pygments import KaboaLexer
from pygments.lexers import get_lexer_by_name, get_lexer_for_filename
from pygments.token import Error, Keyword, Name, Number, Operator, String, _TokenType


def tokens(text: str) -> list[tuple[_TokenType, str]]:
    return list(KaboaLexer().get_tokens(text))


def values(text: str, kind: _TokenType) -> list[str]:
    """The values of all tokens of this type or a subtype of it."""
    return [value for token, value in tokens(text) if token in kind]


RECIPE = """\
---
title: Hot Chocolate
---

# Hot Chocolate

$! @{milk = 500:ml}
$! #{small pot}

Pour the @milk into a #{small pot | pot} -> @{hot milk |- {Hot milk}}.

- Add @{cocoa powder = 1-2:{heaped tbsp}} and **@salt**.

| Ingredient | Amount |
| --- | ---: |
| @milk | 500 ml |

<div>
  <b>raw</b> @not_kaboa
</div>

```python
@decorator
```

[^1]: A footnote with @cocoa.
"""


def test_it_is_registered_with_pygments():
    assert isinstance(get_lexer_by_name("kaboa"), KaboaLexer)
    assert isinstance(get_lexer_for_filename("ramen.kb"), KaboaLexer)
    assert isinstance(get_lexer_for_filename("ramen.kaboa"), KaboaLexer)


def test_the_text_is_kept_and_nothing_is_an_error():
    result = tokens(RECIPE)
    assert "".join(value for _, value in result) == RECIPE
    assert not [value for token, value in result if token is Error]


def test_simple_ingredients_and_cookware():
    assert values("Add @noodles and @Rote_Bete.", Name.Function) == [
        "@noodles",
        "@Rote_Bete",
    ]
    assert values("Use #cups.", Name.Class) == ["#cups"]


def test_braced_ingredients_and_amounts():
    text = "Boil @{water = ~1-2:{heaped tbsp}}."
    assert "".join(values(text, Name.Function)) == "@water "
    assert values(text, Number) == ["1", "2"]
    assert values(text, Name.Builtin) == ["{", "heaped tbsp", "}"]
    assert values(text, Operator) == ["=", "~", "-", ":"]


def test_overrides():
    assert values("@{hot milk |- {Hot milk}}", String) == [" ", "{", "Hot milk", "}"]
    assert values("#{small pot | pot}", String) == [" pot"]


def test_declarations_and_arrows():
    assert values("$! @{milk = 500:ml}", Keyword) == ["$!"]
    assert values("Dice @a. -> @b", Operator) == ["->"]
    assert values("<!-- --> @a", Operator) == []


def test_not_an_element():
    assert values("mail a@b.com", Name.Function) == []
    assert values(r"an escaped \@a", Name.Function) == []
    assert values("`@a`", Name.Function) == []
    assert values("```python\n@a\n```", Name.Function) == []


def test_elements_in_markdown_constructs():
    for text in ("**@a**", "- @a", "> @a", "# @a", "| @a |", "[@a](x)", "[^1]: @a"):
        assert values(text, Name.Function) == ["@a"], text


def test_no_markdown_in_html_blocks():
    assert values("<div>\n@a\n</div>", Name.Function) == []
    assert values("<div>\n@a\n</div>\n\n@b", Name.Function) == ["@b"]


def test_front_matter_is_yaml():
    assert values("---\ntitle: x\n---\n", Name.Tag) == ["title"]
    assert values("a\n---\ntitle: x\n---\n", Name.Tag) == []
