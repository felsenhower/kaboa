import io
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from rich.console import Console, ConsoleOptions, RenderResult
    from rich.text import Text


# Rich is imported where it is needed, so that a run without problems doesn't pay for it.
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

    def _text(self) -> "Text":
        from rich.text import Text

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
        bar = ("|", "bold blue")
        underline = "^" * width + (f" {self.label}" if self.label else "")
        lines = [
            Text.assemble(
                (self.severity, f"bold {self._color}"), (f": {self.message}", "bold")
            ),
            Text.assemble(
                pad,
                ("-->", "bold blue"),
                f" {self.path or '<input>'}:{line_no}:{column + 1}",
            ),
            Text.assemble(f"{pad} ", bar),
            Text.assemble(
                (str(line_no), "bold blue"), " ", bar, f" {line.expandtabs(4)}"
            ),
            Text.assemble(
                f"{pad} ", bar, f" {' ' * indent}", (underline, f"bold {self._color}")
            ),
        ]
        if self.help:
            lines += [
                Text.assemble(f"{pad} ", bar),
                Text.assemble(
                    f"{pad} ",
                    ("=", "bold blue"),
                    " ",
                    ("help", "bold cyan"),
                    f": {self.help}",
                ),
            ]
        # Long lines are left to the terminal; wrapping would misalign the underline.
        return Text("\n").join(lines)

    def __rich_console__(
        self, console: "Console", options: "ConsoleOptions"
    ) -> "RenderResult":
        text = self._text()
        text.no_wrap = True
        text.overflow = "ignore"
        yield text

    def render(self, *, color: bool = False) -> str:
        if not color:
            return self._text().plain
        from rich.console import Console

        buffer = io.StringIO()
        console = Console(
            file=buffer,
            force_terminal=True,
            color_system="standard",
            no_color=False,
            width=10_000,
        )
        console.print(self, end="", crop=False)
        return buffer.getvalue()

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


def print_diagnostic(diagnostic: Diagnostic, *, end: str = "\n") -> None:
    """Print to stderr, in color if it is a terminal."""
    from rich.console import Console

    Console(stderr=True).print(diagnostic, end=end, crop=False)
