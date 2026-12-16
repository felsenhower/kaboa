import json
import sys
from dataclasses import asdict
from pathlib import Path

from kaboa.parser import parse


def main() -> None:
    path = Path(sys.argv[1])
    recipe = parse(path.read_text(encoding="utf-8"))
    print(json.dumps(asdict(recipe), indent=2, ensure_ascii=False, default=str))
