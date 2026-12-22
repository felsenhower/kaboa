<h1 align="center">kaboa</h1>

<p align="center">
     <img src="assets/icon-128.png">
</p>


kaboa is a Markdown extension for hacking cooking recipes that is inspired by [Cooklang](https://cooklang.org/) and Smutje[^smutje].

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
- Visit the [GitHub repo](https://github.com/felsenhower/kaboa)
- Read the [documentation](https://felsenhower.github.io/kaboa/)
