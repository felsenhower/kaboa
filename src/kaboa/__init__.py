import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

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


def _show(path: Path) -> None:
    data = asdict(_load(path))
    del data["warnings"]
    print(json.dumps(data, indent=2, ensure_ascii=False, default=str))


def _check(path: Path) -> None:
    _load(path)


def _compile(path: Path, target: str) -> None:
    recipe = _load(path)
    sys.stdout.write(render_html(recipe) if target == "html" else render_markdown(recipe))


def _lsp() -> None:
    from kaboa.lsp import start
    start()


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="kaboa")
    operations = parser.add_subparsers(dest="operation", required=True, metavar="operation")
    show = operations.add_parser("show", help="print the parsed recipe as JSON")
    show.add_argument("file", type=Path)
    compile_ = operations.add_parser("compile", help="transpile a recipe to Markdown or HTML")
    compile_.add_argument("file", type=Path)
    compile_.add_argument(
        "-t", "--target", choices=["markdown", "html"], default="markdown"
    )
    check = operations.add_parser("check", help="check the syntax of a recipe")
    check.add_argument("file", type=Path)
    operations.add_parser("lsp", help="start the language server")
    return parser


def main() -> None:
    args = _build_parser().parse_args()
    match args.operation:
        case "show":
            _show(args.file)
        case "check":
            _check(args.file)
        case "compile":
            _compile(args.file, args.target)
        case "lsp":
            _lsp()
        case _:
            sys.exit(f"kaboa: `{args.operation}` is not implemented yet")
