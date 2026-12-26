# Configuration

Configuration can be done via a `kaboa.yaml`. kaboa searches for the nearest `kaboa.yaml` above the recipe.

Each config section is described briefly below. For more information, please refer to the [API specifiction](api.md#kaboa.config).

This is the default configuration dumped by `kaboa config --default`:

<!-- DEFAULT_CONFIG -->

## `labels`:

Natural language labels for various terms in compiled recipes.

Use this to localize your HTML output.

## `metadata`:

Control which fields from the YAML frontmatter is kept.

Localize the keys from the YAML frontmatter.

## `markdown`:

Controls the Markdown output format (template strings).

## `html`:

Controls the HTML output.

The stylesheet of the HTML output is the default one, unless `css` or `css-files`
replace it. `extra-css` and `extra-css-files` are added at the end. The options can
be combined: `css` comes before the `css-files`, and `extra-css` before the
`extra-css-files`. Relative paths in `css-files` and `extra-css-files` are relative
to the configuration file. `kaboa config` shows the content of these files instead
of their names.

This is the default css:

<!-- DEFAULT_CSS -->
