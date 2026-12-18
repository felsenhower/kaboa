from collections.abc import Iterator
from importlib.metadata import version

from lsprotocol import types
from pygls.lsp.server import LanguageServer

from kaboa.errors import Diagnostic, KaboaSyntaxError
from kaboa.parser import parse

# Standard token types, so themes color them without extra configuration.
LEGEND = types.SemanticTokensLegend(
    token_types=["variable", "class", "keyword"],
    token_modifiers=["declaration"],
)
_INGREDIENT, _COOKWARE, _KEYWORD = 0, 1, 2
_DECLARATION = 1


def _utf16_length(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def _position(source: str, offset: int) -> types.Position:
    line_start = source.rfind("\n", 0, offset) + 1
    return types.Position(
        line=source.count("\n", 0, offset),
        character=_utf16_length(source[line_start:offset]),
    )


_SEVERITIES = {
    "error": types.DiagnosticSeverity.Error,
    "warning": types.DiagnosticSeverity.Warning,
}


def _to_diagnostic(source: str, diagnostic: Diagnostic) -> types.Diagnostic:
    message = f"{diagnostic.message}: {diagnostic.label}"
    if diagnostic.help:
        message += f"\nhelp: {diagnostic.help}"
    start, end = diagnostic.span
    return types.Diagnostic(
        range=types.Range(_position(source, start), _position(source, end)),
        message=message,
        severity=_SEVERITIES[diagnostic.severity],
        source="kaboa",
    )


def diagnose(source: str) -> list[types.Diagnostic]:
    try:
        recipe = parse(source)
    except KaboaSyntaxError as error:
        return [_to_diagnostic(source, error)]
    return [_to_diagnostic(source, warning) for warning in recipe.warnings]


def _line_pieces(source: str, start: int, end: int) -> Iterator[tuple[int, int, int]]:
    """Split a span into (line, character, length) pieces; tokens can't cross lines."""
    pos = start
    while pos < end:
        newline = source.find("\n", pos, end)
        stop = end if newline == -1 else newline
        if stop > pos:
            position = _position(source, pos)
            yield position.line, position.character, _utf16_length(source[pos:stop])
        pos = stop + 1


def semantic_tokens(source: str) -> list[int]:
    """Encode the kaboa elements as LSP semantic tokens; empty if the source doesn't parse."""
    try:
        recipe = parse(source)
    except KaboaSyntaxError:
        return []
    declarations = {
        (element.declared_at.step, element.declared_at.usage.used_at)
        for element in (*recipe.ingredients.values(), *recipe.cookware.values())
    }
    spans: list[tuple[int, int, int, int]] = []
    for index, step in enumerate(recipe.steps):
        for usage in step.ingredients:
            modifiers = _DECLARATION if (index, usage.used_at) in declarations else 0
            start, end = usage.used_at
            spans.append((step.start + start, step.start + end, _INGREDIENT, modifiers))
        for cookware in step.cookware:
            modifiers = _DECLARATION if (index, cookware.used_at) in declarations else 0
            start, end = cookware.used_at
            spans.append((step.start + start, step.start + end, _COOKWARE, modifiers))
        for start, _ in step.hidden:
            spans.append((step.start + start, step.start + start + 2, _KEYWORD, 0))
        if step.arrow:
            start, end = step.arrow
            spans.append((step.start + start, step.start + end, _KEYWORD, 0))
    spans.sort()

    data: list[int] = []
    previous_line = previous_character = 0
    for start, end, token_type, modifiers in spans:
        for line, character, length in _line_pieces(source, start, end):
            delta_character = (
                character if line != previous_line else character - previous_character
            )
            data += [
                line - previous_line,
                delta_character,
                length,
                token_type,
                modifiers,
            ]
            previous_line, previous_character = line, character
    return data


server = LanguageServer(
    "kaboa",
    version("kaboa"),
    text_document_sync_kind=types.TextDocumentSyncKind.Full,
)


def _publish(ls: LanguageServer, uri: str) -> None:
    source = ls.workspace.get_text_document(uri).source
    ls.text_document_publish_diagnostics(
        types.PublishDiagnosticsParams(uri=uri, diagnostics=diagnose(source))
    )


@server.feature(types.TEXT_DOCUMENT_DID_OPEN)
def did_open(ls: LanguageServer, params: types.DidOpenTextDocumentParams) -> None:
    _publish(ls, params.text_document.uri)


@server.feature(types.TEXT_DOCUMENT_DID_CHANGE)
def did_change(ls: LanguageServer, params: types.DidChangeTextDocumentParams) -> None:
    _publish(ls, params.text_document.uri)


@server.feature(types.TEXT_DOCUMENT_DID_CLOSE)
def did_close(ls: LanguageServer, params: types.DidCloseTextDocumentParams) -> None:
    uri = params.text_document.uri
    ls.text_document_publish_diagnostics(
        types.PublishDiagnosticsParams(uri=uri, diagnostics=[])
    )


@server.feature(types.TEXT_DOCUMENT_SEMANTIC_TOKENS_FULL, LEGEND)
def semantic_tokens_full(
    ls: LanguageServer, params: types.SemanticTokensParams
) -> types.SemanticTokens:
    source = ls.workspace.get_text_document(params.text_document.uri).source
    return types.SemanticTokens(data=semantic_tokens(source))


def start() -> None:
    server.start_io()
