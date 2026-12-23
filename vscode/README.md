# Kaboa for VS Code

Language support for [Kaboa](https://github.com/felsenhower/kaboa) recipe files (`.kb`, `.kaboa`).
Kaboa is a Markdown extension for hacking cooking recipes.

## Features

- Syntax highlighting for Markdown with Kaboa ingredients, cookware, amounts and hidden declarations
- Errors and warnings while you type, such as malformed elements, unused declarations and similar units
- A live HTML preview, like the one of the Markdown extension

```kaboa
# Instant Ramen

Boil @{water = 500:ml}.

Add @noodles and @{spice mix}.

Cook for 4 minutes.
```

## Preview

Run **Kaboa: Open Preview to the Side** (`Ctrl+K V`, or the button in the editor
title) to see the compiled HTML next to the recipe. **Kaboa: Open Preview**
(`Ctrl+Shift+V`) opens it in the same editor group.

The preview follows what you type, not only what you save. The whole buffer is
piped through `kaboa compile -f html - -`, run in the directory of the recipe, so
the nearest `kaboa.yaml` applies and relative images work. If the recipe has an
error, it is shown above the last good preview. Changing a `kaboa.yaml` updates
the preview too.

The HTML is shown without scripts, so a recipe cannot run code in the preview.

## Requirements

The diagnostics and the preview come from Kaboa, so the `kaboa` command has to be installed and be on `$PATH`:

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
| `kaboa.compile.command` | `["kaboa", "compile"]` | The command that compiles a recipe for the preview and for `kaboa.compile.onSave`. The extension adds `-f html` and the input and output. |
| `kaboa.compile.onSave` | `false` | Write the HTML next to the recipe, with the same name and the extension `.html`, whenever it is saved. A recipe with an error is not written. |

Use these if `kaboa` is not on the `PATH` that VS Code sees, for example `["/home/me/.local/bin/kaboa", "lsp"]` and `["/home/me/.local/bin/kaboa", "compile"]`.

## Links

- [GitHub repository](https://github.com/felsenhower/kaboa)
- [Documentation](https://felsenhower.github.io/kaboa/)
- [Issue tracker](https://github.com/felsenhower/kaboa/issues)
