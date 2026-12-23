"""TODO: The API documentation is generated from the docstrings of this package."""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

import yaml

from kaboa.config import Config, find_config, load_config
from kaboa.errors import KaboaSyntaxError, use_color
from kaboa.parser import Recipe, parse
from kaboa.render import render_html, render_markdown

# `-` stands for stdin or stdout.
STDIO = Path("-")
_FORMATS = {"html": "html", "md": "md", "markdown": "md"}
_SUFFIXES = {".html": "html", ".htm": "html", ".md": "md", ".markdown": "md"}
_EXTENSIONS = {"html": ".html", "md": ".md"}


def _load(path: Path) -> Recipe:
    """Parse a file or stdin, printing warnings and exiting on errors."""
    color = use_color(sys.stderr)
    try:
        if path == STDIO:
            source, name = sys.stdin.read(), "<stdin>"
        else:
            source, name = path.read_text(encoding="utf-8"), str(path)
    except OSError as error:
        sys.exit(f"kaboa: cannot read {path}: {error.strerror}")
    try:
        recipe = parse(source, name)
    except KaboaSyntaxError as error:
        print(error.render(color=color), file=sys.stderr)
        sys.exit(1)
    for warning in recipe.warnings:
        print(warning.render(color=color), end="\n\n", file=sys.stderr)
    return recipe


def _show(path: Path, output: str, config_path: Path | None) -> None:
    recipe = _load(path)
    if output == "json":
        data = asdict(recipe)
        del data["warnings"]
        print(json.dumps(data, indent=2, ensure_ascii=False, default=str))
    else:
        # Imported here so the other operations don't pay for rich.
        from kaboa.terminal import print_recipe

        print_recipe(recipe, config=_get_config(path.resolve().parent, config_path))


def _check(path: Path) -> None:
    _load(path)


def _get_config(directory: Path, explicit: Path | None) -> Config:
    """Use the given config, else the nearest `kaboa.yaml` in or above `directory`."""
    path = explicit or find_config(directory)
    if path is None:
        return Config()
    try:
        return load_config(path)
    except KaboaSyntaxError as error:
        print(error.render(color=use_color(sys.stderr)), file=sys.stderr)
        sys.exit(1)
    except OSError as error:
        sys.exit(f"kaboa: cannot read {path}: {error.strerror}")


def _compile(
    input_path: Path,
    output_path: Path | None,
    format: str | None,
    config_path: Path | None,
) -> None:
    if output_path is None and input_path == STDIO:
        sys.exit("kaboa: reading from stdin needs an OUTPUT (use `-` for stdout)")
    if format is None and output_path not in (None, STDIO):
        assert output_path is not None
        format = _SUFFIXES.get(output_path.suffix.lower())
    format = _FORMATS.get(format or "html", "html")
    if output_path is None:
        output_path = input_path.with_suffix(_EXTENSIONS[format])
    if (
        input_path != STDIO
        and output_path != STDIO
        and input_path.resolve() == output_path.resolve()
    ):
        sys.exit(f"kaboa: refusing to overwrite the input {input_path}")

    directory = Path.cwd() if input_path == STDIO else input_path.resolve().parent
    config = _get_config(directory, config_path)
    recipe = _load(input_path)
    render = render_html if format == "html" else render_markdown
    text = render(recipe, config=config)
    if output_path == STDIO:
        sys.stdout.write(text)
        return
    try:
        output_path.write_text(text, encoding="utf-8")
    except OSError as error:
        sys.exit(f"kaboa: cannot write {output_path}: {error.strerror}")


def _config(config_path: Path | None, default: bool) -> None:
    # TODO: Currently this spams `!!python/object` lines.
    # We should fix this.
    if default:
        print(yaml.dump(Config()))
        return
    directory = Path.cwd()
    config = _get_config(directory, config_path)
    print(yaml.dump(config))


def _lsp() -> None:
    from kaboa.lsp import start

    start()


def _add_config_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "-c",
        "--config",
        type=Path,
        help="configuration file (default: the nearest kaboa.yaml above the recipe)",
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="kaboa")
    operations = parser.add_subparsers(
        dest="operation", required=True, metavar="operation"
    )
    show = operations.add_parser("show", help="print the parsed recipe")
    show.add_argument("file", type=Path)
    output = show.add_mutually_exclusive_group()
    output.add_argument(
        "--pretty",
        dest="output",
        action="store_const",
        const="pretty",
        help="colored terminal view (default)",
    )
    output.add_argument(
        "--json",
        dest="output",
        action="store_const",
        const="json",
        help="the parsed recipe as JSON",
    )
    show.set_defaults(output="pretty")
    _add_config_option(show)
    compile_ = operations.add_parser(
        "compile",
        help="transpile a recipe to HTML or Markdown",
        description="Transpile a recipe. Use `-` for INPUT to read stdin and for "
        "OUTPUT to write stdout. Without OUTPUT, the input's name with the "
        "format's extension is used.",
    )
    compile_.add_argument("file", type=Path, metavar="INPUT")
    compile_.add_argument("output_file", type=Path, nargs="?", metavar="OUTPUT")
    compile_.add_argument(
        "-f",
        "--format",
        choices=list(_FORMATS),
        help="output format (default: from OUTPUT's extension, else html)",
    )
    _add_config_option(compile_)
    check = operations.add_parser("check", help="check the syntax of a recipe")
    check.add_argument("file", type=Path)
    operations.add_parser("lsp", help="start the language server")
    config = operations.add_parser("config", help="show the current configuration")
    config.add_argument(
        "-d",
        "--default",
        action="store_true",
        help="show the default configuration",
    )
    config.set_defaults(default=False)
    _add_config_option(config)
    return parser


def main() -> None:
    args = _build_parser().parse_args()
    match args.operation:
        case "show":
            _show(args.file, args.output, args.config)
        case "check":
            _check(args.file)
        case "compile":
            _compile(args.file, args.output_file, args.format, args.config)
        case "lsp":
            _lsp()
        case "config":
            _config(args.config, args.default)
        case _:
            sys.exit(f"kaboa: `{args.operation}` is not implemented yet")
