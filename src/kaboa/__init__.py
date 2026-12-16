import json
import sys
from dataclasses import asdict
from pathlib import Path

from kaboa.errors import KaboaSyntaxError, use_color
from kaboa.parser import parse


def main() -> None:
    path = Path(sys.argv[1])
    try:
        recipe = parse(path.read_text(encoding="utf-8"), str(path))
    except KaboaSyntaxError as error:
        print(error.render(color=use_color(sys.stderr)), file=sys.stderr)
        sys.exit(1)
    print(json.dumps(asdict(recipe), indent=2, ensure_ascii=False, default=str))
