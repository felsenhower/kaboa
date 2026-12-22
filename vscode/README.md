# Kaboa for VS Code

Language support for [Kaboa](https://github.com/felsenhower/kaboa) recipe files (`.kb`, `.kaboa`).
Kaboa is a Markdown extension for hacking cooking recipes.

## Features

- Syntax highlighting for Markdown with Kaboa ingredients, cookware, amounts and hidden declarations
- Errors and warnings while you type, such as malformed elements, unused declarations and similar units

```kaboa
# Instant Ramen

Boil @{water = 500:ml}.

Add @noodles and @{spice mix}.

Cook for 4 minutes.
```

## Requirements

The diagnostics come from the Kaboa language server, so the `kaboa` command has to be installed and be on `$PATH`:

```shell
$ uv tool install kaboa
# or:
$ pip install kaboa
```

Syntax highlighting works without it.

## Settings

| Setting | Default | Description |
| --- | --- | --- |
| `kaboa.server.command` | `["kaboa", "lsp"]` | The executable that starts the language server, followed by its arguments. Reload the window after changing it. |

Use this if `kaboa` is not on the `PATH` that VS Code sees, for example `["/home/me/.local/bin/kaboa", "lsp"]`.

## Links

- [GitHub repository](https://github.com/felsenhower/kaboa)
- [Documentation](https://felsenhower.github.io/kaboa/)
- [Issue tracker](https://github.com/felsenhower/kaboa/issues)
