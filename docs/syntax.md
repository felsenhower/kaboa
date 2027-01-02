# Syntax

Kaboa is *not* a markup language for cooking recipes, because kaboa is not a language!

Instead, kaboa is an *extension* to Markdown.

The distinction is important, because

1. there is no grammar that is used to parse entire kaboa files[^grammar], and...
1. because of the above, you can use whatever Markdown variant you please with kaboa[^markdown].

[^grammar]: There are of course grammars for parsing the individual kaboa elements (ingredients, cookware, ...), but the kaboa parser only determines their source span and does not care about any Markdown that surrounds them. There is however a canonical Markdown dialect[^markdown].

[^markdown]: The canonical Markdown dialects of kaboa are [GitHub Flavored Markdown](https://github.github.com/gfm/) or simply [Commonmark](https://spec.commonmark.org/0.31.2/). That is because we use [comrak](https://github.com/kivikakk/comrak) to compile Markdown to HTML, so when you're targeting HTML output, only Markdown that comrak understands is supported.
The Visual Studio Code plugin and sublime syntax also make some assumptions about the Markdown dialect, but this is only visual.

Kaboa recipes are made up from [steps](#steps) that contain Markdown, [ingredients](#ingredients), and [cookware](#cookware).

## Steps

Like most cooking recipes, a kaboa recipe is split into steps.

Steps are separated by empty lines (lines that only contain whitespace).

Steps can optionally declare [Intermediate Products](#intermediate-products) at the end.

## Elements

[Ingredients](#ingredients), [Cookware](#cookware), and [Timers](#timers) are all kinds of kaboa elements. They each have one corresponding leading character that starts their definition:

- Ingredients: `@`
- Cookware: `#`
- Timers: `%`

### Simple and Braced Elements

Elements come in two flavours: *simple* and *braced*:

*Simple*: The leading character is followed by a string of letters, numbers, and underscores (the first character must not be a number). Examples: `#!kaboa @onions`, `#!kaboa #pot`. This is effectively the same rules that Python has for identifier names. Unicode is supported, so `#!kaboa @crème` is fine. 

*Braced*: The leading character is followed by an opening brace, followed by arbitrary Markdown, followed by a closing brace. Examples: `#!kaboa @{diced onions}`, `#!kaboa #{large pot}`. This is handy for multi-word elements. Braced definitions also have some additional features. For more information, read the paragraphs about the individual elements.

### Usages and Declarations

In contrast to other cooking recipe languages, elements can be *declared* and *(re-)used* in kaboa.

This means that when you use an ingredient twice, they actually refer to the same element. The first *usage* of an element acts as its *declaration*. For example, when you specify somewhere in your recipes that you need two onions via `#!kaboa @{onions = 2}` (see [Amounts](#amounts)), you can simply write `#!kaboa @onions` later and it will refer to the same 2 onions.

This is a very powerful mechanism when combined with [overriding display texts](#overriding-display-texts).

Declarations can also be done in [hidden blocks](#hidden-blocks) which you can use to declare elements in a central location.

## Ingredients

Ingredients are defined using the `@` symbol. They can be *simple* (e.g. `#!kaboa @onions`), or *braced* (e.g. `#!kaboa @{diced onions}`).

In the braced version, you can also specify amounts (via `=`) or override the display text (via `|` and `|-`). If you want to use this together with multi-word ingredient names, you have to use double-bracing, e.g. `#!kaboa @{{sliced onions} = 500:g}`.

### Amounts

Amounts can be specified by using the `=` operator, e.g. `#!kaboa @{onions = 2}`.

If you want to use a unit, you can separated it from the number by using `:`, e.g. `#!kaboa @{flour = 500:g}`. You can also use multi-word units if you wrap them in braces, e.g. `#!kaboa @{sugar = 1:{heaped tbsp}}`. Ranges are supported via `-`, e.g. `#!kaboa @{onions = 1-2}`. You can use a `~` to mean "approximately" or "ca.", e.g. `#!kaboa @{water = ~100:ml}` would be rendered to "water – ca. 100 ml". Decimals and fractions are supported, so `#!kaboa @{sugar = 1/2:tbsp}` and `#!kaboa @{sugar = 12.5:g}` are fine.

Alternatively, amounts can also be free text if you wrap them in braces, e.g. `#!kaboa @{salt = {a pinch}}`.

!!! note

    The `=-` operator is not documented yet, but it's also not completely fleshed out.

### Overriding Display Texts

There are many situations in which one would like to override the display text of an ingredient, e.g.

- because the text is long and cumbersome and you don't want to type it more than once,
- to match grammatical case of the surrounding text, or
- to have a different text in the ingredient list and the cooking steps.

Overriding the display text can be done with the `|` operator:

```kaboa
Dice the @{beets | {pre-cooked beetroot} = 500:g}.

Put the @beets into a #pot.
```

When the `|` operator is used in the *declaration* of an ingredient (i.e. its first usage), the display text override is applied to all following occurrences as well. You can still use the `|` operator later if you want to override it differently.

Additionally, the `|-` operator can be used to override the display text *only* for the ingredient list. It can only be used in the ingredient's declaration. Usually, it makes sense to use this in a [hidden block](#hidden-blocks):

```kaboa
$! @{beets |- {pre-cooked beetroot} | {beetroot} = 500:g}

Dice the @beets.

Put the @{beets | {beautiful beets}} into a #pot.
```

In this example, the ingredient list would show "pre-cooked beetroot", the first step would be "Dice the beetroot.", and the second step would be "Put the beautiful beets into a pot".

### Intermediate Products

You can specify that a cooking step produces an intermediate product which you can use later by using the arrow operator (`->`):

```kaboa
Dice the @onions. -> @{diced onions}

Put the @{diced onions} into a pot.
```

Intermediate products do not appear in the ingredient list since they are produced in-place from the ingredients.

Intermediate products must be *declared* in an arrow expression, i.e. they must not be *used*  before one. This also means that they cannot be mentioned in a hidden block or produced as the output of multiple arrow expressions.

Intermediate products can use the `|` operator to override their display text, but they cannot use the `|-` operator since they do not appear in the ingredients list.

## Cookware

Cookware is defined using the `#` symbol. It can be *simple* (e.g. `#!kaboa #pot`), or *braced* (e.g. `#!kaboa #{large pot}`).

In the braced version, you can use the `|` and `|-` operators to override the display text. It works exactly the same as with [ingredients](#ingredients), so please refer to its [Overriding Display Texts](#overriding-display-texts) section.

## Timers

!!! note

    Planned feature

Timers are declared with the `%` symbol like `%{30 minutes}`.

## Comments

Kaboa doesn't have a special comment syntax, so you can simply use HTML comments:

```kaboa
Mince the @{garlic = 3:cloves}. <!-- this was originally 2 cloves... -->
```

A comment can span several lines, including blank lines. Kaboa skips the entire comment when counting steps and reading ingredients, cookware, and arrows.

## Metadata

[YAML frontmatter](https://docs.github.com/en/contributing/writing-for-github-docs/using-yaml-frontmatter) is supported.

We follow the conventions for canonical metadata from [Cooklang](https://cooklang.org/docs/conventions/).

When used (i.e. when the document begins with `---`), YAML frontmatter must be syntactically correct or the kaboa compiler will throw an error. The data contained must be a mapping (or object in JSON terms, or dict in Python terms).

A title can be specified via a level-1 headings (either `#!kaboa # My Recipe` or via `#!kaboa <h1>My Recipe</h1>`), via the YAML frontmatter, or both.

When `title` is given, but a level-1 heading is missing, the title is inserted in the compiled recipe as a heading.

When `title` is missing, but a level-1 heading is given, the title is taken from the first heading.

When both the `title` and a level-1 heading are present, the metadata of the recipe will contain `title`, and the recipe will render its level-1 heading as given.

## Hidden Blocks

Hidden blocks are lines that begin with `$!`.

They can be used to declare ingredients or cookware. This is useful for when you want to list all your ingredients in a central place, including their amounts, or when you want to declare shorthands for ingredients or cookware.

Hidden blocks can only contain ingredient and cookware, and no other Markdown.

## Arrow Expressions

The arrow operator `->` can be used to declare [intermediate products](#intermediate-products) at the end of a step.

An arrow expression can only contain ingredient declarations. Everything else will result in a compilation error.