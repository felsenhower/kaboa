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
