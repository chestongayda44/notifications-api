import re
from itertools import count

import mistune
from mistune.block_parser import BlockParser
from mistune.inline_parser import InlineParser
from mistune.plugins.footnotes import footnotes
from mistune.plugins.table import table

from notifications_utils import MAGIC_SEQUENCE, magic_sequence_regex
from notifications_utils.formatters import create_sanitised_html_for_url

LINK_STYLE = "word-wrap: break-word; color: #1D70B8;"

# Notify’s markdown is a dialect of CommonMark:
# – block quotes (insets) start with a caret, not a right angle bracket
# – bullets can be `*`, `-` or `•`, with or without a space after them
# – `+` never starts a list
# – emphasis, strong, strikethrough and code spans are not markup
_NOTIFY_LIST_PATTERN = (
    r"^(?P<list_1> {0,3})" r"(?P<list_2>[*-]|\d{1,9}\.)" r"(?P<list_3>[ \t]+|[ \t].+)$"
)
_NOTIFY_PLUS_LINE_PATTERN = r"^ {0,3}\+[^\n]*$"
_NOTIFY_BLOCK_QUOTE_PATTERN = r"^ {0,3}\^(?P<quote_1>[^\n])"
_NOTIFY_ATX_HEADING_PATTERN = r"^ {0,3}(?P<atx_1>#{1,6})(?!#+)(?P<atx_2>[^\n]*?)$"
_NOTIFY_URL_PATTERN = r"""https?:\/\/[^\s<]+[^<.,:"')\]\s]"""

_BLOCK_QUOTE_MARKER = re.compile(r"^ {0,3}\^ ?")
_BULLET = re.compile(r"^( *)([*-]|\d{1,9}\.)([ \t].*)$")
_BULLET_CHARACTER = re.compile(r"^( *)•")
_BULLET_WITHOUT_SPACE = re.compile(r"^( *)([*-]|\d{1,9}\.)(?=[^\s*\-_|])")
_CODE_FENCE = re.compile(r"^ {0,3}(?:`{3,}|~{3,})")
_THEMATIC_BREAK = re.compile(
    r"^ {0,3}((?:-[ \t]*){3,}|(?:_[ \t]*){3,}|(?:\*[ \t]*){3,})$"
)
_AMPERSAND_NOT_ENTITY = re.compile(r"&(?!#?\w+;)")


def _escape_html(text):
    """Escape `&<>`, leaving existing HTML entities and quotes alone"""
    text = _AMPERSAND_NOT_ENTITY.sub("&amp;", text)
    return text.replace("<", "&lt;").replace(">", "&gt;")


def normalise_lists(text):
    """
    Rewrite Notify’s lists into the ones CommonMark understands, so that
    – `•one`, `*one` and `- one` all start a list
    – a bullet indented by any amount starts a nested list
    """
    lines = text.split("\n")
    in_code_fence = False
    nesting = []
    for index, line in enumerate(lines):
        if _CODE_FENCE.match(line):
            in_code_fence = not in_code_fence
        if in_code_fence or _THEMATIC_BREAK.match(line):
            continue
        line = _BULLET_CHARACTER.sub(r"\1-", line)
        line = _BULLET_WITHOUT_SPACE.sub(r"\1\2 ", line)
        lines[index] = _reindent_bullet(line, nesting)
    return "\n".join(lines)


def _reindent_bullet(line, nesting):
    """
    Indent a bullet to line up with the list it belongs to, given the list
    of (indentation in the template, indentation in the output, marker) of
    the lists it’s nested inside
    """
    bullet = _BULLET.match(line)
    if not bullet:
        return line
    indent, marker, text = (
        len(bullet.group(1)),
        bullet.group(2),
        bullet.group(3),
    )
    while nesting and indent < nesting[-1][0]:
        nesting.pop()
    if nesting and indent == nesting[-1][0]:
        nesting[-1] = (indent, nesting[-1][1], marker)
    elif nesting:
        parent_indent, parent_marker = nesting[-1][1], nesting[-1][2]
        nesting.append((indent, parent_indent + len(parent_marker) + 1, marker))
    elif indent > 3:
        # indented by enough to be a code block, not a list
        return line
    else:
        nesting.append((indent, indent, marker))
    return "{}{}{}".format(" " * nesting[-1][1], marker, text)


class NotifyBlockParser(BlockParser):
    SPECIFICATION = dict(
        BlockParser.SPECIFICATION,
        atx_heading=_NOTIFY_ATX_HEADING_PATTERN,
        block_quote=_NOTIFY_BLOCK_QUOTE_PATTERN,
        list=_NOTIFY_LIST_PATTERN,
        plus_line=_NOTIFY_PLUS_LINE_PATTERN,
    )
    DEFAULT_RULES = tuple(
        rule for rule in BlockParser.DEFAULT_RULES if rule != "list"
    ) + ("plus_line", "list")

    def parse_plus_line(self, m, state):
        """
        Lines starting with a plus aren’t lists, but they do start a new
        paragraph
        """
        line = state.get_line(state.cursor)
        state.append_token({"type": "paragraph", "text": line})
        state.cursor += len(line)
        return state.cursor

    def parse_block_quote(self, m, state):
        """
        Parse an inset, which is marked up with carets::

            ^ inset text
            ^ more inset text
        """
        text = ""
        while state.cursor < state.cursor_max:
            line = state.get_line(state.cursor)
            if _BLOCK_QUOTE_MARKER.match(line):
                text += _BLOCK_QUOTE_MARKER.sub("", line, count=1)
                state.cursor += len(line)
            elif line.strip():
                # a line without a caret continues the inset it follows
                text += line
                state.cursor += len(line)
            else:
                blank_lines, cursor = self._skip_blank_lines(state)
                if cursor is None:
                    break
                text += blank_lines
                state.cursor = cursor

        child = state.child_state(text)
        if state.depth() >= self.max_nested_level - 1:
            rules = [
                rule
                for rule in self.block_quote_rules
                if rule not in ("block_quote", "list")
            ]
        else:
            rules = self.block_quote_rules
        self.parse(child, rules)
        state.append_token({"type": "block_quote", "children": child.tokens})
        return state.cursor

    @staticmethod
    def _skip_blank_lines(state):
        """
        Blank lines only stay inside an inset if another caret follows them
        """
        blank_lines = ""
        cursor = state.cursor
        while cursor < state.cursor_max:
            line = state.get_line(cursor)
            if line.strip():
                break
            blank_lines += "\n"
            cursor += len(line)
        if cursor < state.cursor_max and _BLOCK_QUOTE_MARKER.match(
            state.get_line(cursor)
        ):
            return blank_lines, cursor
        return "", None


class NotifyInlineParser(InlineParser):
    SPECIFICATION = dict(InlineParser.SPECIFICATION, url_link=_NOTIFY_URL_PATTERN)
    DEFAULT_RULES = (
        "escape",
        "link",
        "auto_link",
        "auto_email",
        "inline_html",
        "linebreak",
        "url_link",
    )

    def parse_auto_link(self, m, state):
        return self._parse_notify_auto_link(m.group(0)[1:-1], m, state)

    def parse_auto_email(self, m, state):
        return self._parse_notify_auto_link(m.group(0)[1:-1], m, state, is_email=True)

    def parse_url_link(self, m, state):
        return self._parse_notify_auto_link(m.group(0), m, state)

    def _parse_notify_auto_link(self, url, m, state, is_email=False):
        if state.in_link:
            self.process_text(m.group(0), state)
        else:
            state.append_token(
                {"type": "auto_link", "attrs": {"url": url, "is_email": is_email}}
            )
        return m.end()


class NotifyMarkdown(mistune.Markdown):
    def parse(self, s, state=None):
        return super().parse(normalise_lists(s), state)


class NotifyLetterMarkdownPreviewRenderer(mistune.HTMLRenderer):
    def __init__(self):
        super().__init__(escape=False)

    def text(self, text):
        return _escape_html(text)

    def block_code(self, code, info=None):  # noqa
        return code.strip("\n")

    def block_html(self, html):
        return html.strip()

    def block_quote(self, text):
        return text

    def heading(self, text, level, **attrs):  # noqa
        if level == 1:
            return "<h2>{}</h2>\n".format(text)
        return self.paragraph(text)

    def thematic_break(self):
        return '<div class="page-break">&nbsp;</div>'

    def paragraph(self, text):
        if text.strip():
            return "<p>{}</p>".format(text)
        return ""

    def table(self, text):  # noqa
        return ""

    def auto_link(self, url, is_email=False):  # noqa
        return "<strong>{}</strong>".format(
            url.replace("http://", "").replace("https://", "")
        )

    def image(self, text, url, title=None):  # noqa
        return ""

    def linebreak(self):
        return "<br>"

    def list(self, text, ordered, **attrs):  # noqa
        return "<{tag}>\n{text}</{tag}>\n".format(
            tag="ol" if ordered else "ul", text=text
        )

    def list_item(self, text):
        return "<li>{}</li>\n".format(text.strip())

    def link(self, text, url, title=None):  # noqa
        return "{}: {}".format(text, self.auto_link(url))

    def footnote_ref(self, key, index):  # noqa
        return ""

    def footnote_item(self, text, key, index):  # noqa
        return text

    def footnotes(self, text):
        return text


class NotifyEmailMarkdownRenderer(NotifyLetterMarkdownPreviewRenderer):
    def heading(self, text, level, **attrs):  # noqa
        if level == 1:
            return (
                '<h2 style="Margin: 0 0 20px 0; padding: 0; '
                'font-size: 27px; line-height: 35px; font-weight: bold; color: #0B0C0C;">'
                "{}"
                "</h2>"
            ).format(text)
        return self.paragraph(text)

    def thematic_break(self):
        return '<hr style="border: 0; height: 1px; background: #B1B4B6; Margin: 30px 0 30px 0;">'

    def linebreak(self):
        return "<br />"

    def list(self, text, ordered, **attrs):  # noqa
        return (
            (
                '<table role="presentation" style="padding: 0 0 20px 0;">'
                "<tr>"
                '<td style="font-family: Helvetica, Arial, sans-serif;">'
                '<ol style="Margin: 0 0 0 20px; padding: 0; list-style-type: decimal;">'
                "{}"
                "</ol>"
                "</td>"
                "</tr>"
                "</table>"
            ).format(text)
            if ordered
            else (
                '<table role="presentation" style="padding: 0 0 20px 0;">'
                "<tr>"
                '<td style="font-family: Helvetica, Arial, sans-serif;">'
                '<ul style="Margin: 0 0 0 20px; padding: 0; list-style-type: disc;">'
                "{}"
                "</ul>"
                "</td>"
                "</tr>"
                "</table>"
            ).format(text)
        )

    def list_item(self, text):
        return (
            '<li style="Margin: 5px 0 5px; padding: 0 0 0 5px; font-size: 19px;'
            'line-height: 25px; color: #0B0C0C;">'
            "{}"
            "</li>"
        ).format(text.strip())

    def paragraph(self, text):
        if text.strip():
            return (
                '<p style="Margin: 0 0 20px 0; font-size: 19px; line-height: 25px; color: #0B0C0C;">{}</p>'
            ).format(text)
        return ""

    def block_quote(self, text):
        return (
            "<blockquote "
            'style="Margin: 0 0 20px 0; border-left: 10px solid #B1B4B6;'
            'padding: 15px 0 0.1px 15px; font-size: 19px; line-height: 25px;"'
            ">"
            "{}"
            "</blockquote>"
        ).format(text)

    def link(self, text, url, title=None):
        return ('<a style="{}"{}{}>{}</a>').format(
            LINK_STYLE,
            ' href="{}"'.format(url),
            ' title="{}"'.format(title) if title else "",
            text,
        )

    def auto_link(self, url, is_email=False):
        if is_email:
            return url
        return create_sanitised_html_for_url(url, style=LINK_STYLE)


class NotifyPlainTextEmailMarkdownRenderer(NotifyEmailMarkdownRenderer):
    COLUMN_WIDTH = 65

    def heading(self, text, level, **attrs):  # noqa
        if level == 1:
            return "".join(
                (
                    self.linebreak() * 3,
                    text,
                    self.linebreak(),
                    "-" * self.COLUMN_WIDTH,
                )
            )
        return self.paragraph(text)

    def thematic_break(self):
        return self.paragraph("=" * self.COLUMN_WIDTH)

    def linebreak(self):
        return "\n"

    def list(self, text, ordered, **attrs):  # noqa
        def _get_list_marker():
            decimal = count(1)
            return lambda _: "{}.".format(next(decimal)) if ordered else "•"

        return "".join(
            (
                self.linebreak(),
                re.sub(
                    magic_sequence_regex,
                    _get_list_marker(),
                    text,
                ),
            )
        )

    def list_item(self, text):
        return "".join(
            (
                self.linebreak(),
                MAGIC_SEQUENCE,
                " ",
                text.strip(),
            )
        )

    def paragraph(self, text):
        if text.strip():
            return "".join(
                (
                    self.linebreak() * 2,
                    text,
                )
            )
        return ""

    def block_quote(self, text):
        return text

    def link(self, text, url, title=None):
        return "".join(
            (
                text,
                " ({})".format(title) if title else "",
                ": ",
                url,
            )
        )

    def auto_link(self, url, is_email=False):  # noqa
        return url


class NotifyEmailPreheaderMarkdownRenderer(NotifyPlainTextEmailMarkdownRenderer):
    def heading(self, text, level, **attrs):  # noqa
        return self.paragraph(text)

    def thematic_break(self):
        return ""

    def link(self, text, url, title=None):  # noqa
        return "".join(
            (
                text,
                " ({})".format(title) if title else "",
            )
        )


def _notify_markdown(renderer):
    return NotifyMarkdown(
        renderer=renderer,
        block=NotifyBlockParser(),
        inline=NotifyInlineParser(hard_wrap=True),
        plugins=[table, footnotes],
    )


notify_email_markdown = _notify_markdown(NotifyEmailMarkdownRenderer())
notify_plain_text_email_markdown = _notify_markdown(
    NotifyPlainTextEmailMarkdownRenderer()
)
notify_email_preheader_markdown = _notify_markdown(
    NotifyEmailPreheaderMarkdownRenderer()
)
notify_letter_preview_markdown = _notify_markdown(NotifyLetterMarkdownPreviewRenderer())
