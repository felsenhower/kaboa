import os
from typing import TextIO

from colors import color as ansi


def use_color(stream: TextIO) -> bool:
    return stream.isatty() and "NO_COLOR" not in os.environ


class Diagnostic:
    """A message about a source span, rendered in the style of rustc."""

    severity = "error"
    _color = "red"

    def __init__(
        self,
        message: str,
        source: str,
        span: tuple[int, int],
        label: str,
        *,
        path: str | None = None,
        help: str | None = None,
    ) -> None:
        self.message = message
        self.source = source
        # (start, end) offsets into `source`.
        self.span = span
        self.label = label
        self.path = path
        self.help = help

    def render(self, *, color: bool = False) -> str:
        def paint(text: str, fg: str | None = None) -> str:
            return ansi(text, fg=fg, style="bold") if color else text

        start, end = self.span
        source = self.source
        line_start = source.rfind("\n", 0, start) + 1
        line_end = source.find("\n", start)
        if line_end == -1:
            line_end = len(source)
        line_no = source.count("\n", 0, start) + 1
        column = start - line_start
        # Underline only the first line of a multi-line span.
        end = max(min(end, line_end), start + 1)

        line = source[line_start:line_end]
        indent = len(line[:column].expandtabs(4))
        width = len(line[column : end - line_start].expandtabs(4)) or 1

        pad = " " * len(str(line_no))
        bar = paint("|", "blue")
        underline = paint(
            "^" * width + (f" {self.label}" if self.label else ""), self._color
        )
        lines = [
            f"{paint(self.severity, self._color)}{paint(': ' + self.message)}",
            f"{pad}{paint('-->', 'blue')} {self.path or '<input>'}:{line_no}:{column + 1}",
            f"{pad} {bar}",
            f"{paint(str(line_no), 'blue')} {bar} {line.expandtabs(4)}",
            f"{pad} {bar} {' ' * indent}{underline}",
        ]
        if self.help:
            lines += [
                f"{pad} {bar}",
                f"{pad} {paint('=', 'blue')} {paint('help', 'cyan')}: {self.help}",
            ]
        return "\n".join(lines)

    def __str__(self) -> str:
        return self.render()


class KaboaSyntaxError(Diagnostic, Exception):
    """An error; parsing stops at the first one."""

    def __init__(self, *args, **kwargs) -> None:
        Diagnostic.__init__(self, *args, **kwargs)
        Exception.__init__(self, self.message)


class KaboaWarning(Diagnostic):
    """A problem that doesn't stop parsing."""

    severity = "warning"
    _color = "yellow"
