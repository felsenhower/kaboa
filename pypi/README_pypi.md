# kaboa

kaboa is a Markdown extension for hacking cooking recipes.

## Installation

```shell
$ uv tool install kaboa
# or:
$ pip install kaboa
```

## Usage

A simple kaboa recipe looks like this:

```
# Instant Ramen

Boil @{water = 500:ml}.

Add @noodles and @{spice mix}.

Cook for 4 minutes.
```

Recipes can be compiled to HTML or Markdown via `kaboa compile`, or pretty-printed to the terminal with `kaboa show`.

For more information:
- Run `kaboa --help`
- Visit the [GitHub repo](https://github.com/felsenhower/kaboa)
- Read the [documentation](https://felsenhower.github.io/kaboa/)
