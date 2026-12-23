# Syntax specification

Kaboa is *not* a markup language for cooking recipe, because kaboa is not a language!

Instead, kaboa is an *extension* to Markdown.

The distinction is important, because

1. there is no grammar that is used to parse entire kaboa files, and...
1. because of the above, you can use whatever Markdown variant you please with kaboa.

## Steps

Like most cooking recipes, a kaboa recipe is split into steps.

Steps are separated by empty lines (lines that only contain whitespace).

Steps can optionally declare [Intermediate Products](#intermediate-products) at the end.

## Elements

[Ingredients](#ingredients), [Cookware](#cookware), and [Timers](#timers) are all kinds of kaboa elements. They each have one corresponding leading character that starts their definition:

- Ingredients: `@`
- Cookware: `#`
- Timers: `%`

They come in two flavours: *simple* and *braced*:

*Simple*: The leading character is followed by a string of letters, numbers, and underscores (the first character must not be a number). Examples: `@onions`, `#pot`. This is effectively the same rules that Python has for identifier names. Unicode is supported, so `@crème` is fine. 

*Braced*: The leading character is followed by an opening brace, followed by arbitrary Markdown, followed by a closing brace. Examples: `@{diced onions}`, `#{large pot}`. This is handy for multi-word elements. Braced definitions also have some additional features. For more information, read the paragraphs about the individual elements.

## Ingredients

Ingredients are defined using the `@` symbol. They can be *simple* (e.g. `@onions`), or *braced* (e.g. `@{diced onions}`).

### Amounts

### Intermediate Products

## Cookware

## Timers

## Comments

## Metadata

## Hidden Blocks
