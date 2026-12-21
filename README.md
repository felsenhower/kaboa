# kaboa

kaboa is a Markdown extension for hacking cooking recipes that is inspired by [Cooklang](https://cooklang.org/) and Smutje[^smutje]

[^smutje]: Smutje was a cooking recipe language in the ancient times of the internet.

## Usage

A simple kaboa recipe looks like this:

```
# Instant Ramen

Boil @{water = 500:ml}.

Add @noodles and @{spice mix}.

Cook for 4 minutes.
```

You can install the kaboa CLI via `uv` or `pip`:

```shell
$ uv tool install kaboa
# or:
$ pip install kaboa
```

Recipes can be compiled to HTML or Markdown via `kaboa compile`, or pretty-printed to the terminal with `kaboa show`.

For the recipe above, the compiled HTML might look like this:

![Example HTML](./examples/ramen.png)
