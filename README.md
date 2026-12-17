# kaboa

Run lints, tests, type-checks:

```shell
$ just check
```

Run without installing:

```shell
$ uv run python -m kaboa --help
$ uvx . --help
```

Install locally
```shell
$ uv tool install --editable .
$ kaboa --help
```

Build VS Code extension (needs `npm`)
```shell
$ cd vscode
$ npm install
```

Test the extension: Open repo in VS Code and select Run -> Start Debugging.


---

TODO:

- Add warnings:
    - Multiple h1 headings detected
    - Ingredient that was declared in an invisible block was not used outside of it.
    - Units that are very similar (e.g. "tbsp" vs. "tbsp.", but not "g" vs. "mg")
- LSP / VS Code Extension:
    - Ingredients are displayed in white; also parse amounts and color numbers differently.
    - Fix syntax highlighting in code blocks; kaboa elements must not be detected.
