# Tips and Tricks

## Sublime Syntax

You can find a `sublime-syntax` definition for kaboa in the repository at [`/syntax/Kaboa.sublime-syntax`](https://raw.githubusercontent.com/felsenhower/kaboa/refs/heads/main/syntax/Kaboa.sublime-syntax).

## Typst Interoperability

Currently, there is no kaboa package for Typst. Writing one would require rewriting the parser in a language that we can compile to WebAssembly (e.g. Rust).

You can use the [Sublime syntax](#sublime-syntax) file inside Typst to get syntax highlighting for kaboa:

````typst
#show raw.where(lang: "kaboa"): set raw(syntaxes: "Kaboa.sublime-syntax")

```kaboa
# Instant Ramen

Boil @{water = 500:ml}.

Add @noodles and @{spice mix}.

Cook for 4 minutes.
```
````

If you want to render kaboa recipes in Typst, your best bet at the moment is probably compiling kaboa files into JSON and reading that with Typst, rendering the contained Markdown with something like [cmarker](https://typst.app/universe/package/cmarker).

