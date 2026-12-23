"""A Pygments lexer for Kaboa, registered as the `kaboa` language.

Kaboa is a Markdown extension, so this is a compact Markdown lexer with the Kaboa
elements added. The states follow `syntax/Kaboa.sublime-syntax`.
"""

import re
from collections.abc import Iterator

from pygments.lexer import RegexLexer, bygroups, default, include, using
from pygments.lexers import get_lexer_by_name
from pygments.lexers.data import YamlLexer
from pygments.token import (
    Comment,
    Generic,
    Keyword,
    Name,
    Number,
    Operator,
    Punctuation,
    String,
    Text,
    Whitespace,
    _TokenType,
)
from pygments.util import ClassNotFound, get_bool_opt

# Not after a word character (e-mail addresses, `&#39;`) or a backslash (escape).
_START = r"(?<![\w&\\])"
_IDENTIFIER = r"[^\W\d]\w*"

_RAW_TAGS = ("pre", "script", "style", "textarea")
_BLOCK_TAGS = (
    "address|article|aside|base|basefont|blockquote|body|caption|center|col|colgroup"
    "|dd|details|dialog|dir|div|dl|dt|fieldset|figcaption|figure|footer|form|frame"
    "|frameset|h[1-6]|head|header|hr|html|iframe|legend|li|link|main|menu|menuitem"
    "|nav|noframes|ol|optgroup|option|p|param|section|source|summary|table|tbody|td"
    "|tfoot|th|thead|title|tr|track|ul"
)

_Token = tuple[int, _TokenType, str]


def _group(token: _TokenType) -> list:
    """The inside of a `{...}`, which may nest; entered after the opening brace."""
    return [
        (r"\{", token, "#push"),
        (r"\}", token, "#pop"),
        (r"\\.", String.Escape),
        (r"[^{}\\]+", token),
    ]


def _line(token: _TokenType) -> list:
    """The rest of a heading line."""
    return [
        (r"\n", Whitespace, "#pop"),
        include("kaboa"),
        (r"[^\n@#\-\\]+", token),
        (r".", token),
    ]


def _span(token: _TokenType, end: str) -> list:
    """Inline markup that ends at `end` or at the end of the line."""
    return [
        (end, token, "#pop"),
        (r"(?=\n)", Text, "#pop"),
        include("kaboa"),
        include("escapes"),
        include("code-spans"),
        (r"\w+", token),
        (r"[^\S\n]+", token),
        (r".", token),
    ]


class KaboaLexer(RegexLexer):
    """For Kaboa recipes: Markdown with ingredients, cookware and amounts."""

    name = "Kaboa"
    url = "https://felsenhower.github.io/kaboa/"
    aliases = ["kaboa"]  # noqa: RUF012
    filenames = ["*.kb", "*.kaboa"]  # noqa: RUF012
    flags = re.MULTILINE

    def __init__(self, **options: object) -> None:
        self.handlecodeblocks = get_bool_opt(options, "handlecodeblocks", True)
        super().__init__(**options)

    def _fence(self, match: re.Match[str]) -> Iterator[_Token]:
        """A fenced code block, highlighted with the lexer of its language."""
        indent, fence, language, rest, code, end = match.groups()
        yield match.start(1), Whitespace, indent
        yield match.start(2), String.Backtick, fence
        if language:
            yield match.start(3), String.Backtick, language
        yield match.start(4), Text, rest
        lexer = None
        if language and self.handlecodeblocks:
            try:
                lexer = get_lexer_by_name(language)
            except ClassNotFound:
                pass
        if lexer is None:
            yield match.start(5), String, code
        else:
            for index, token, value in lexer.get_tokens_unprocessed(code):
                yield match.start(5) + index, token, value
        yield match.start(6), String.Backtick, end

    tokens = {  # noqa: RUF012
        ###[ BLOCKS ]##########################################################
        "root": [
            # Only at the very start of the text.
            (
                r"\A(---)([ \t]*\n)([\s\S]*?)(^(?:---|\.{3})[ \t]*$\n?)",
                bygroups(Punctuation, Whitespace, using(YamlLexer), Punctuation),
            ),
            (
                (
                    r"^( {0,3})((?:`{3,}(?![^\n]*`))|(?:~{3,}))[ \t]*([\w+#.-]*)"
                    r"([^\n]*\n)([\s\S]*?)(^ {0,3}\2[`~]*[ \t]*(?:\n|\Z)|\Z)"
                ),
                _fence,
            ),
            include("html-blocks"),
            (r"^([ \t]*)(\$!)", bygroups(Whitespace, Keyword), "declaration"),
            (r"^( {0,3})(?=\|)", Whitespace, "table-row"),
            (r"^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$\n?", Punctuation),
            (
                r"^( {0,3})(#)([ \t]+|(?=\n))",
                bygroups(Whitespace, Generic.Heading, Whitespace),
                "heading",
            ),
            (
                r"^( {0,3})(#{2,6})([ \t]+|(?=\n))",
                bygroups(Whitespace, Generic.Subheading, Whitespace),
                "subheading",
            ),
            (r"^( {0,3}(?:>[ ]?)+)", Punctuation),
            (
                r"^( {0,3})(\[\^[^\]\s]+\])(:)",
                bygroups(Whitespace, Name.Label, Punctuation),
            ),
            (
                (
                    r"^( {0,3})(\[)([^\]^\n][^\]\n]*)(\])(:)([ \t]*)(<[^>\n]*>|\S+)?"
                    r"([ \t]*)(\".*?\"|'.*?'|\(.*?\))?([ \t]*\n)"
                ),
                bygroups(
                    Whitespace,
                    Punctuation,
                    Name.Label,
                    Punctuation,
                    Punctuation,
                    Whitespace,
                    Name.Attribute,
                    Whitespace,
                    String,
                    Whitespace,
                ),
            ),
            (
                r"^([ \t]*)([*+-]|\d{1,9}[.)])([ \t]+)",
                bygroups(Whitespace, Keyword, Whitespace),
            ),
            include("inline"),
        ],
        "heading": _line(Generic.Heading),
        "subheading": _line(Generic.Subheading),
        # A header row is only recognized with a leading pipe.
        "table-row": [
            (r"\n", Whitespace, "#pop"),
            (r"\|", Punctuation),
            (r":?-+:?(?=[ \t]*(?:\||\n))", Punctuation),
            include("inline"),
        ],
        ###[ HTML BLOCKS ]####################################################
        "html-blocks": [
            *(
                (
                    r"^( {0,3})(?=<(?i:" + tag + r")(?:[ \t>]|$))",
                    Whitespace,
                    "html-block-" + tag,
                )
                for tag in _RAW_TAGS
            ),
            (
                r"^( {0,3})(?=</?(?i:" + _BLOCK_TAGS + r")(?:[ \t]|/?>|$))",
                Whitespace,
                "html-block",
            ),
            (
                (
                    r"^( {0,3})(?=(?:<[A-Za-z][A-Za-z0-9-]*(?:\s[^>]*)?/?>"
                    r"|</[A-Za-z][A-Za-z0-9-]*\s*>)[ \t]*$)"
                ),
                Whitespace,
                "html-block",
            ),
        ],
        # Ends at the first blank line.
        "html-block": [
            (r"^(?=[ \t]*\n)", Text, "#pop"),
            include("html-content"),
        ],
        # Ends at the closing tag of the element that started it.
        **{
            "html-block-" + tag: [
                (
                    r"(</)((?i:" + tag + r"))(>)",
                    bygroups(Punctuation, Name.Tag, Punctuation),
                    "#pop",
                ),
                include("html-content"),
            ]
            for tag in _RAW_TAGS
        },
        "html-content": [
            include("html-markup"),
            (r"(</?)([A-Za-z][A-Za-z0-9-]*)", bygroups(Punctuation, Name.Tag)),
            (r"/?>", Punctuation),
            (r"[A-Za-z_:][\w:.-]*(?==)", Name.Attribute),
            (r"\"[^\"]*\"", String.Double),
            (r"'[^']*'", String.Single),
            (r"[^\S\n]+", Whitespace),
            (r"\n", Whitespace),
            (r"[^\s<>\"'&]+", Text),
            (r".", Text),
        ],
        # Comments, processing instructions, declarations and entities.
        "html-markup": [
            (r"<!--[\s\S]*?-->", Comment.Multiline),
            (r"<!\[CDATA\[[\s\S]*?\]\]>", Comment.Preproc),
            (r"<\?[\s\S]*?\?>", Comment.Preproc),
            (r"<![A-Za-z][^>]*>", Comment.Preproc),
            (r"&(?:[A-Za-z0-9]+|#\d+|#[Xx][0-9A-Fa-f]+);", Name.Entity),
        ],
        ###[ INLINES ]########################################################
        "inline": [
            include("kaboa"),
            include("escapes"),
            include("code-spans"),
            include("emphasis"),
            (r"\[\^[^\]\s]+\]", Name.Label),
            (r"!?\[(?=[^\]\n]*\](?:\(|\[))", Punctuation, "link-text"),
            (r"<(?:https?|ftp|mailto):[^>\s]+>", Name.Attribute),
            (
                (
                    r"<[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+"
                    r"(?:\.[A-Za-z0-9-]+)*>"
                ),
                Name.Attribute,
            ),
            (
                r"(?<![\w@])(?:https?|ftp)://[^\s<>)\]]*[^\s<>)\].,;:!?'\"]",
                Name.Attribute,
            ),
            include("html-markup"),
            (r"</?[A-Za-z][A-Za-z0-9-]*(?:\s[^>\n]*)?/?>", Name.Tag),
            (r"\w+", Text),
            (r"[^\S\n]+", Whitespace),
            (r"\n", Whitespace),
            (r".", Text),
        ],
        "escapes": [
            (r"\\[-+*/!\"#$%&'(),.:;<=>?@\[\\\]^_`{|}~]", String.Escape),
        ],
        "code-spans": [
            (r"``(?:[^`]|`(?!`))+``", String.Backtick),
            (r"`[^`\n]+`", String.Backtick),
        ],
        # Emphasis is limited to one line, so an unclosed `*` cannot swallow the rest.
        "emphasis": [
            (r"\*\*(?=\S)", Generic.Strong, "bold-asterisks"),
            (r"(?<!\w)__(?=\S)", Generic.Strong, "bold-underscores"),
            (r"\*(?=[^\s*])", Generic.Emph, "italic-asterisk"),
            (r"(?<!\w)_(?=[^\s_])", Generic.Emph, "italic-underscore"),
            (r"~~(?=\S)", Generic.Deleted, "strikethrough"),
        ],
        "bold-asterisks": _span(Generic.Strong, r"\*\*"),
        "bold-underscores": _span(Generic.Strong, r"__(?!\w)"),
        "italic-asterisk": _span(Generic.Emph, r"\*"),
        "italic-underscore": _span(Generic.Emph, r"_(?!\w)"),
        "strikethrough": _span(Generic.Deleted, r"~~"),
        "link-text": [
            (r"\]", Punctuation, ("#pop", "link-target")),
            (r"(?=\n)", Text, "#pop"),
            include("kaboa"),
            include("escapes"),
            include("code-spans"),
            (r"\w+", Name.Tag),
            (r"[^\S\n]+", Name.Tag),
            (r".", Name.Tag),
        ],
        "link-target": [
            (
                r"(\()([^)\n]*)(\))",
                bygroups(Punctuation, Name.Attribute, Punctuation),
                "#pop",
            ),
            (
                r"(\[)([^\]\n]*)(\])",
                bygroups(Punctuation, Name.Label, Punctuation),
                "#pop",
            ),
            default("#pop"),
        ],
        ###[ KABOA ]##########################################################
        "kaboa": [
            # Not `-->` (HTML comments) and not escaped.
            (r"(?<![-\\])->", Operator),
            include("kaboa-element"),
        ],
        "kaboa-element": [
            (_START + "@" + _IDENTIFIER, Name.Function),
            (
                _START + r"(@)(\{)",
                bygroups(Name.Function, Punctuation),
                "ingredient",
            ),
            (_START + "#" + _IDENTIFIER, Name.Class),
            (_START + r"(#)(\{)", bygroups(Name.Class, Punctuation), "cookware"),
        ],
        # Only ingredients and cookware may follow `$!`.
        "declaration": [
            (r"\n", Whitespace, "#pop"),
            include("kaboa-element"),
            (r"[^\n@#]+", Text),
            (r"[@#]", Text),
        ],
        "ingredient": [
            (r"\}", Punctuation, "#pop"),
            include("amount"),
            include("override"),
            (r"\\.", String.Escape),
            (r"\{", Name.Function, "ingredient-group"),
            (r"[^{}\\=|]+", Name.Function),
        ],
        "ingredient-group": _group(Name.Function),
        "cookware": [
            (r"\}", Punctuation, "#pop"),
            include("override"),
            (r"\\.", String.Escape),
            (r"\{", Name.Class, "cookware-group"),
            (r"[^{}\\|]+", Name.Class),
        ],
        "cookware-group": _group(Name.Class),
        # `| text` for the text and `|- text` for the list.
        "override": [
            (r"\|-?", Operator, "override-text"),
        ],
        "override-text": [
            (r"(?=[=|}])", Text, "#pop"),
            (r"\\.", String.Escape),
            (r"\{", String, "override-group"),
            (r"[^{}\\=|]+", String),
        ],
        "override-group": _group(String),
        # `= 500:g` and `=- 500:g`.
        "amount": [
            (r"=-?", Operator, "amount-body"),
        ],
        "amount-body": [
            (r"(?=\})", Text, "#pop"),
            (r"~", Operator),
            # Before the numbers, so that a unit like `15m` stays one unit.
            (r"(?<=:)[^\s{}\\:]+", Name.Builtin),
            (r":", Operator),
            (r"\d+/\d+|\d+\.\d+|\.\d+|\d+", Number),
            (r"(?<=\d)-(?=[\d.])", Operator),
            (r"\{", Name.Builtin, "unit-group"),
            (r"\\.", String.Escape),
            (r"\s+", Whitespace),
            (r"[^{}\\]", Text),
        ],
        "unit-group": _group(Name.Builtin),
    }
