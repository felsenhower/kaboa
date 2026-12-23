<h1 align="center">kaboa</h1>

<p align="center">
     <img src="assets/icon-128.png">
</p>


kaboa is a Markdown extension for hacking cooking recipes that is inspired by [Cooklang](https://cooklang.org/) and Smutje[^smutje].

[^smutje]: Smutje was a cooking recipe language in the ancient times of the internet.

## Installation

You can install the kaboa CLI via `uv` or `pip`:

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

## Gallery

<table>
  <tr>
    <td align="center" valign="middle" width="50%">
      <img src="examples/ramen_html.png" alt="Example html output.">
      <br>
      <sub>HTML output of <code>kaboa compile</code>.</sub>
    </td>
    <td align="center" valign="middle">
      <img src="examples/ramen_term.svg" alt="Example terminal output.">
      <br>
      <sub>Terminal output of <code>kaboa show</code>.</sub>
    </td>
  </tr>
</table>

For more information:
- Run `kaboa --help`
- Read the [documentation](https://felsenhower.github.io/kaboa/)

## Visual Studio Code Extension

There is also a [VSCode Extension](https://marketplace.visualstudio.com/items?itemName=felsenhower.kaboa) that is available on the Marketplace.

It supports syntax highlighting and warnings / errors via the kaboa lsp. The latter requires `kaboa` to be installed (see [Installation](#installation)).

## Changelog

### Upcoming

- Add `kaboa config` to dump configuration.
- Add live preview to the VS Code extension.
- Add Sublime syntax file.

### 0.1.0

- Initial release.
