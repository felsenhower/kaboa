import json
import subprocess
import sys

from lsprotocol import types

from kaboa.lsp import diagnose, semantic_tokens

INGREDIENT, COOKWARE, KEYWORD = 0, 1, 2
DECLARATION = 1


def decode(data):
    """Turn relative semantic token data into (line, character, length, type, modifiers)."""
    tokens = []
    line = character = 0
    for i in range(0, len(data), 5):
        delta_line, delta_character, length, token_type, modifiers = data[i : i + 5]
        line += delta_line
        character = character + delta_character if delta_line == 0 else delta_character
        tokens.append((line, character, length, token_type, modifiers))
    return tokens


def test_no_diagnostics_for_valid_source():
    assert diagnose("---\ntitle: x\n---\n\nAdd @salt to a #pot.") == []


def test_diagnostic_for_syntax_error():
    (diagnostic,) = diagnose("Fine.\n\nAdd @{oops")
    assert (diagnostic.range.start.line, diagnostic.range.start.character) == (2, 5)
    assert (diagnostic.range.end.line, diagnostic.range.end.character) == (2, 6)
    assert diagnostic.message.startswith("unclosed brace: this brace is never closed")
    assert "help:" in diagnostic.message
    assert diagnostic.source == "kaboa"


def test_diagnostic_columns_are_utf16():
    # The emoji is one character in Python but two UTF-16 code units.
    (diagnostic,) = diagnose("\N{GRINNING FACE} Add @{oops")
    assert diagnostic.range.start.character == 8


def test_warnings_are_published_as_warning_diagnostics():
    (diagnostic,) = diagnose("$! @cheese\n\nAdd salt.")
    assert diagnostic.severity == types.DiagnosticSeverity.Warning
    assert (diagnostic.range.start.line, diagnostic.range.start.character) == (0, 3)
    assert (diagnostic.range.end.line, diagnostic.range.end.character) == (0, 10)
    assert diagnostic.message.startswith(
        "ingredient `cheese` is declared in a hidden block but never used outside of it"
    )


def test_diagnostic_for_frontmatter_error():
    (diagnostic,) = diagnose("---\ntitle: a: b\n---\n")
    assert diagnostic.range.start.line == 1
    assert diagnostic.message.startswith("invalid YAML in front matter")


def test_semantic_tokens():
    source = "$! @water\n\nAdd @water to a #pot."
    assert decode(semantic_tokens(source)) == [
        (0, 0, 2, KEYWORD, 0),
        (0, 3, 6, INGREDIENT, DECLARATION),
        (2, 4, 6, INGREDIENT, 0),
        (2, 16, 4, COOKWARE, DECLARATION),
    ]


def test_semantic_tokens_split_multiline_elements():
    assert decode(semantic_tokens("Add @{a\nb} now.")) == [
        (0, 4, 3, INGREDIENT, DECLARATION),
        (1, 0, 2, INGREDIENT, DECLARATION),
    ]


def test_semantic_tokens_utf16_columns():
    tokens = decode(semantic_tokens("\N{GRINNING FACE} @salt"))
    assert tokens == [(0, 3, 5, INGREDIENT, DECLARATION)]


def test_no_semantic_tokens_for_invalid_source():
    assert semantic_tokens("Add @{oops") == []


def _send(process, message):
    body = json.dumps({"jsonrpc": "2.0", **message}).encode()
    process.stdin.write(b"Content-Length: %d\r\n\r\n%s" % (len(body), body))
    process.stdin.flush()


def _receive(process):
    length = 0
    while line := process.stdout.readline().strip():
        name, _, value = line.partition(b":")
        if name.lower() == b"content-length":
            length = int(value)
    return json.loads(process.stdout.read(length))


def _receive_until(process, predicate):
    while not predicate(message := _receive(process)):
        pass
    return message


def test_server_over_stdio():
    process = subprocess.Popen(
        [sys.executable, "-m", "kaboa", "lsp"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    try:
        assert process.stdin is not None
        assert process.stdout is not None
        _send(
            process,
            {
                "id": 1,
                "method": "initialize",
                "params": {"processId": None, "rootUri": None, "capabilities": {}},
            },
        )
        response = _receive_until(process, lambda m: m.get("id") == 1)
        provider = response["result"]["capabilities"]["semanticTokensProvider"]
        assert provider["legend"]["tokenTypes"] == ["variable", "class", "keyword"]
        _send(process, {"method": "initialized", "params": {}})

        uri = "file:///tmp/test.kaboa"
        _send(
            process,
            {
                "method": "textDocument/didOpen",
                "params": {
                    "textDocument": {
                        "uri": uri,
                        "languageId": "kaboa",
                        "version": 1,
                        "text": "Add @{oops",
                    }
                },
            },
        )
        published = _receive_until(
            process, lambda m: m.get("method") == "textDocument/publishDiagnostics"
        )
        assert len(published["params"]["diagnostics"]) == 1

        _send(
            process,
            {
                "method": "textDocument/didChange",
                "params": {
                    "textDocument": {"uri": uri, "version": 2},
                    "contentChanges": [{"text": "Add @salt."}],
                },
            },
        )
        published = _receive_until(
            process, lambda m: m.get("method") == "textDocument/publishDiagnostics"
        )
        assert published["params"]["diagnostics"] == []

        _send(
            process,
            {
                "id": 2,
                "method": "textDocument/semanticTokens/full",
                "params": {"textDocument": {"uri": uri}},
            },
        )
        response = _receive_until(process, lambda m: m.get("id") == 2)
        assert decode(response["result"]["data"]) == [
            (0, 4, 5, INGREDIENT, DECLARATION)
        ]

        _send(process, {"id": 3, "method": "shutdown", "params": None})
        _receive_until(process, lambda m: m.get("id") == 3)
        _send(process, {"method": "exit", "params": None})
        assert process.wait(timeout=10) == 0
    finally:
        process.kill()
        if process.stdin is not None:
            process.stdin.close()
        if process.stdout is not None:
            process.stdout.close()
