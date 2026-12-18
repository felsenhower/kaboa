import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from kaboa.config import Config, find_config, load_config
from kaboa.errors import KaboaSyntaxError, use_color
from kaboa.parser import Recipe, parse
from kaboa.render import render_html, render_markdown


def _load(path: Path) -> Recipe:
    """Parse a file, printing warnings and exiting on errors."""
    color = use_color(sys.stderr)
    try:
        recipe = parse(path.read_text(encoding="utf-8"), str(path))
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

        print_recipe(recipe, config=_config(path, config_path))


def _check(path: Path) -> None:
    _load(path)


def _config(recipe_path: Path, explicit: Path | None) -> Config:
    """Use the given config, else the nearest `kaboa.yaml` above the recipe."""
    path = explicit or find_config(recipe_path.resolve().parent)
    if path is None:
        return Config()
    try:
        return load_config(path)
    except KaboaSyntaxError as error:
        print(error.render(color=use_color(sys.stderr)), file=sys.stderr)
        sys.exit(1)
    except OSError as error:
        sys.exit(f"kaboa: cannot read {path}: {error.strerror}")


def _compile(path: Path, target: str, config_path: Path | None) -> None:
    config = _config(path, config_path)
    recipe = _load(path)
    render = render_html if target == "html" else render_markdown
    sys.stdout.write(render(recipe, config=config))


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
        "compile", help="transpile a recipe to Markdown or HTML"
    )
    compile_.add_argument("file", type=Path)
    compile_.add_argument(
        "-t", "--target", choices=["markdown", "html"], default="markdown"
    )
    _add_config_option(compile_)
    check = operations.add_parser("check", help="check the syntax of a recipe")
    check.add_argument("file", type=Path)
    operations.add_parser("lsp", help="start the language server")
    return parser


def main() -> None:
    args = _build_parser().parse_args()
    match args.operation:
        case "show":
            _show(args.file, args.output, args.config)
        case "check":
            _check(args.file)
        case "compile":
            _compile(args.file, args.target, args.config)
        case "lsp":
            _lsp()
        case _:
            sys.exit(f"kaboa: `{args.operation}` is not implemented yet")
