# CLI usage

```
kaboa <operation> ...
```

Run `kaboa --help` or `kaboa <operation> --help` for all options.

## `kaboa show`

Print the parsed recipe.

```shell
$ kaboa show recipe.kb           # colored terminal view (--pretty, the default)
$ kaboa show --json recipe.kb    # the parsed recipe as JSON
```

## `kaboa compile`

Transpile a recipe to HTML or Markdown.

```shell
$ kaboa compile recipe.kb               # writes recipe.html
$ kaboa compile recipe.kb recipe.md     # the format follows the extension
$ kaboa compile -f md recipe.kb -       # `-` writes to stdout
```

Without `OUTPUT`, the input's name with the format's extension is used. Use `-` as `INPUT` to read from stdin. The format is taken from `-f/--format`, else from the extension of `OUTPUT`, else it is HTML.

## `kaboa check`

Check the syntax of a recipe. Errors end the command with a non-zero exit status; warnings are printed.

```shell
$ kaboa check recipe.kb
```

## `kaboa lsp`

Start the language server. Editors start it themselves; see [Installation](installation.md#editor-support).

## `kaboa config`

Print the current config as yaml. Can be used with `--default` to get the default config.

## Configuration

`show` and `compile` read the nearest `kaboa.yaml` above the recipe. Pass another file with `-c/--config`.

For documentation on `kaboa.yaml`, please refer to the [API specifiction](../api/#kaboa.config).

This is the default configuration dumped by `kaboa config --default`:

```yaml
labels:
  ingredients: Ingredients
  cookware: Cookware
  steps: Steps
  ingredient: Ingredient
  amount: Amount
  used_in: Steps
  approximate: ca.
metadata:
  allow:
  - .*
  deny: []
  labels: {}
markdown:
  ingredient: '**{name}**'
  cookware: '*{name}*'
html:
  css: null
  extra-css: ''
  css-files: []
  extra-css-files: []
```

The stylesheet of the HTML output is the default one, unless `css` or `css-files`
replace it. `extra-css` and `extra-css-files` are added at the end. The options can
be combined: `css` comes before the `css-files`, and `extra-css` before the
`extra-css-files`. Relative paths in `css-files` and `extra-css-files` are relative
to the configuration file. `kaboa config` shows the content of these files instead
of their names.