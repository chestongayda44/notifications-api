"""
Notify’s markdown renderers, built on mistune 3.

Notify’s markdown dialect differs from CommonMark: block quotes use `^`
instead of `>`, bullets may be `•`, `*` or `-` (but not `+`), markers do not
need a trailing space, and emphasis/code spans are not supported. Those
differences are expressed here through mistune’s public extension points — a
translation of Notify syntax into CommonMark, parser subclasses that only
change rule patterns, and renderer subclasses — so that upgrading mistune is a
version bump rather than a rewrite.
"""

import re
from itertools import count

import mistune
from mistune.helpers import BLOCK_TAGS, PRE_TAGS
from mistune.plugins.table import table

from notifications_utils import MAGIC_SEQUENCE, magic_sequence_regex
from notifications_utils.formatters import (
    create_sanitised_html_for_url,
    escape_markdown_text,
    is_safe_url,
)

LINK_STYLE = "word-wrap: break-word; color: #1D70B8;"

# Notify block quotes are marked with `^`, so a leading `>` is literal text
NOTIFY_BLOCK_QUOTE_LINE = re.compile(r"^( {0,3})\^")
COMMONMARK_BLOCK_QUOTE_LINE = re.compile(r"^( {0,3})>")
BLANK_LINE = re.compile(r"^[ \t]*$")
CODE_FENCE_LINE = re.compile(r"^ {0,3}(`{3,}|~{3,})")

# Notify bullets are `•`, `*` or `-`, and neither they nor ordered markers
# need a space before the item text
NOTIFY_LIST_LINE = re.compile(
    r"^(?P<indent>[ \t]*)(?P<marker>[\u2022*-]|\d{1,9}\.)(?P<text>[ \t]*[^\s*].*)?$"
)
NOTIFY_BULLET = "\u2022"
# lines that start with a bullet character but are not list items
THEMATIC_BREAK_LINE = re.compile(
    r"^ {0,3}((?:-[ \t]*){3,}|(?:_[ \t]*){3,}|(?:\*[ \t]*){3,})$"
)
TABLE_DELIMITER_LINE = re.compile(
    r"^ {0,3}\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)+\|?$"
)

# bare urls, e.g. `https://example.com`, are turned into links
NOTIFY_URL_PATTERN = r"""https?:\/\/[^\s<]+[^<.,:"')\]\s]"""

# `+ item` is not a list in Notify: each line is its own paragraph
NOTIFY_PLUS_PARAGRAPH_PATTERN = r"^ {0,3}\+(?P<notify_plus_1>[ \t]*|[ \t]*.+)$"

# an HTML block starts with a block-level tag, whether or not the tag has
# attributes, e.g. both `<div class="x">` and `<script>`
BLOCK_HTML_PATTERN = (
    r"^ {0,3}(?:"
    r"(?:</?(" + "|".join(BLOCK_TAGS + PRE_TAGS) + r")(?:[ \t]+|(?=/?>)|\n|$))"
    r"|<!--"
    r"|<\?"
    r"|<![A-Z]"
    r"|<!\[CDATA\[)"
)


class NotifyBlockParser(mistune.BlockParser):
    """Notify’s block syntax: a heading needs no space after its hashes, `1)`
    does not start a list, and only Notify’s own block-level HTML tags are
    treated as HTML blocks (anything else is part of a paragraph)."""

    SPECIFICATION = {
        **mistune.BlockParser.SPECIFICATION,
        "atx_heading": r"^ {0,3}(?P<atx_1>#{1,6})(?!#+)(?P<atx_2>[ \t]+|[ \t]*\S[^\n]*?)$",
        "list": (
            r"^(?P<list_1> {0,3})"
            r"(?P<list_2>[*-]|\d{1,9}\.)"
            r"(?P<list_3>[ \t]*|[ \t].+)$"
        ),
        "block_html": BLOCK_HTML_PATTERN,
    }

    DEFAULT_RULES = tuple(
        "block_html" if rule == "raw_html" else rule
        for rule in mistune.BlockParser.DEFAULT_RULES
    )

    def parse_atx_heading(self, m, state):
        end_pos = super().parse_atx_heading(m, state)
        token = state.last_token()
        if not token["text"] and m.group("atx_2"):
            # a heading of only whitespace keeps a single space of content
            token.pop("text")
            token["children"] = [{"type": "text", "raw": " "}]
        return end_pos


class NotifyInlineParser(mistune.InlineParser):
    """Notify’s inline syntax: no emphasis and no code spans, and `<url>` or
    `<email>` render like a bare url rather than like a markdown link."""

    DEFAULT_RULES = tuple(
        rule
        for rule in mistune.InlineParser.DEFAULT_RULES
        if rule not in ("emphasis", "codespan")
    )

    def parse_auto_link(self, m, state):
        return _rewrite_links_as_autolinks(
            m, state, super().parse_auto_link, is_email=False
        )

    def parse_auto_email(self, m, state):
        return _rewrite_links_as_autolinks(
            m, state, super().parse_auto_email, is_email=True
        )


def _rewrite_links_as_autolinks(m, state, parse, *, is_email):
    tokens_before = len(state.tokens)
    end_pos = parse(m, state)
    for token in state.tokens[tokens_before:]:
        if token["type"] == "link":
            url = token["attrs"]["url"]
            if is_email:
                url = url.removeprefix("mailto:")
            token.clear()
            token.update(
                {
                    "type": "notify_autolink",
                    "attrs": {"url": url, "is_email": is_email},
                }
            )
    return end_pos


def parse_notify_plus_paragraph(block, m, state):
    state.append_token({"type": "paragraph", "text": m.group(0).strip()})
    return m.end() + 1


def parse_notify_url(inline, m, state):
    text = m.group(0)
    if state.in_link:
        inline.process_text(text, state)
    else:
        state.append_token(
            {"type": "notify_autolink", "attrs": {"url": text, "is_email": False}}
        )
    return m.end()


def notify_syntax(md):
    """mistune plugin for the parts of Notify’s dialect that need new rules."""
    md.block.register(
        "notify_plus_paragraph",
        NOTIFY_PLUS_PARAGRAPH_PATTERN,
        parse_notify_plus_paragraph,
        before="list",
    )
    md.inline.register("notify_url", NOTIFY_URL_PATTERN, parse_notify_url)


def translate_notify_syntax(text):
    """Rewrite Notify’s block syntax into CommonMark.

    Block quotes are marked with `^` rather than `>`, so a literal `>` at the
    start of a line is escaped to keep it literal, and blank lines between two
    `^` blocks stay inside the quote, which is how Notify has always rendered
    consecutive quoted blocks. List markers get the space that CommonMark
    requires, and `•` becomes an ordinary bullet.
    """
    lines = text.split("\n")
    list_indents = _ListIndents()
    quote_indexes = set()
    in_code_fence = False
    for index, line in enumerate(lines):
        if CODE_FENCE_LINE.match(line):
            in_code_fence = not in_code_fence
        elif not in_code_fence and NOTIFY_BLOCK_QUOTE_LINE.match(line):
            quote_indexes.add(index)

    translated = []
    in_code_fence = False
    for index, line in enumerate(lines):
        if CODE_FENCE_LINE.match(line):
            in_code_fence = not in_code_fence
        elif not in_code_fence:
            if index in quote_indexes:
                line = NOTIFY_BLOCK_QUOTE_LINE.sub(r"\1>", line)
            elif COMMONMARK_BLOCK_QUOTE_LINE.match(line):
                line = COMMONMARK_BLOCK_QUOTE_LINE.sub(r"\1\\>", line)
            elif BLANK_LINE.match(line) and _blank_line_is_inside_quote(
                lines, quote_indexes, index
            ):
                line = ">"
            else:
                line = list_indents.translate(line)
        translated.append(line)

    return "\n".join(translated)


class _ListIndents:
    """Rewrites Notify’s list markers as CommonMark ones.

    As well as giving a marker the space CommonMark needs after it, this
    re-indents nested items: Notify nests a list as soon as its items are
    indented at all, whereas CommonMark needs them indented to the width of
    the marker of the item they are nested in.
    """

    def __init__(self):
        self._stack = []

    def translate(self, line):
        if THEMATIC_BREAK_LINE.match(line) or TABLE_DELIMITER_LINE.match(line):
            self._stack = []
            return line

        match = NOTIFY_LIST_LINE.match(line)
        if not match:
            if line and not line.startswith((" ", "\t")):
                self._stack = []
            return line

        indent = len(match.group("indent").expandtabs(4))
        marker = match.group("marker")
        if marker == NOTIFY_BULLET:
            marker = "*"
        text = (match.group("text") or "").strip()

        while self._stack and indent <= self._stack[-1]["indent"]:
            self._stack.pop()

        translated_indent = self._stack[-1]["content_offset"] if self._stack else 0
        self._stack.append(
            {
                "indent": indent,
                "content_offset": translated_indent + len(marker) + 1,
            }
        )

        return "{}{} {}".format(" " * translated_indent, marker, text).rstrip()


def _blank_line_is_inside_quote(lines, quote_indexes, index):
    """Is this blank line between two quoted blocks?"""
    before = (i for i in range(index - 1, -1, -1) if not BLANK_LINE.match(lines[i]))
    after = (i for i in range(index + 1, len(lines)) if not BLANK_LINE.match(lines[i]))
    return next(before, None) in quote_indexes and next(after, None) in quote_indexes


class NotifyRendererMixin:
    """Rendering that is shared by every Notify renderer, most importantly
    refusing to make links out of URLs with an unsafe scheme."""

    def text(self, text):
        return escape_markdown_text(text)

    def inline_html(self, html):
        return html

    def block_html(self, html):
        return html.rstrip("\n")

    def block_code(self, code, info=None):
        return code.rstrip("\n")

    def image(self, text, url, title=None):
        return ""

    def table(self, text):
        return ""

    def table_head(self, text):
        return ""

    def table_body(self, text):
        return ""

    def table_row(self, text):
        return ""

    def table_cell(self, text, align=None, head=False):
        return ""

    def notify_autolink(self, url, is_email=False):
        return self.autolink(url, is_email=is_email)

    def blank_line(self):
        return ""

    def softbreak(self):
        return self.linebreak()


class NotifyLetterMarkdownPreviewRenderer(NotifyRendererMixin, mistune.HTMLRenderer):
    def block_quote(self, text):
        return text

    def heading(self, text, level, **attrs):
        if level == 1:
            return super().heading(text, 2)
        return self.paragraph(text)

    def thematic_break(self):
        return '<div class="page-break">&nbsp;</div>'

    def paragraph(self, text):
        if text.strip():
            return "<p>{}</p>".format(text)
        return ""

    def autolink(self, link, is_email=False):
        return "<strong>{}</strong>".format(
            link.replace("http://", "").replace("https://", "")
        )

    def linebreak(self):
        return "<br>"

    def list_item(self, text):
        return "<li>{}</li>\n".format(text.strip())

    def link(self, text, url, title=None):
        return "{}: {}".format(text, self.autolink(url))


class NotifyEmailMarkdownRenderer(NotifyLetterMarkdownPreviewRenderer):
    def heading(self, text, level, **attrs):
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

    def list(self, text, ordered, **attrs):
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
        if not is_safe_url(url):
            return text
        return ('<a style="{}"{}{}>{}</a>').format(
            LINK_STYLE,
            ' href="{}"'.format(url),
            ' title="{}"'.format(title) if title else "",
            text,
        )

    def autolink(self, link, is_email=False):
        if is_email:
            return link
        return create_sanitised_html_for_url(link, style=LINK_STYLE)


class NotifyPlainTextEmailMarkdownRenderer(NotifyEmailMarkdownRenderer):
    COLUMN_WIDTH = 65

    def heading(self, text, level, **attrs):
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

    def list(self, text, ordered, **attrs):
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

    def autolink(self, link, is_email=False):
        return link


class NotifyEmailPreheaderMarkdownRenderer(NotifyPlainTextEmailMarkdownRenderer):
    def heading(self, text, level, **attrs):
        return self.paragraph(text)

    def thematic_break(self):
        return ""

    def link(self, text, url, title=None):
        return "".join(
            (
                text,
                " ({})".format(title) if title else "",
            )
        )


class NotifyMarkdownParser(mistune.Markdown):
    def _iter_render(self, tokens, state):
        # mistune strips spaces around block text; Notify keeps them, because
        # its plain text renderers pass content through as written
        for token in tokens:
            if "text" in token:
                token["children"] = self.inline(
                    token.pop("text").strip("\r\n"), state.env
                )
            elif "children" in token:
                token["children"] = list(self._iter_render(token["children"], state))
            yield token


class NotifyMarkdown:
    """A mistune markdown instance that understands Notify’s dialect."""

    def __init__(self, renderer):
        self._markdown = NotifyMarkdownParser(
            renderer=renderer,
            block=NotifyBlockParser(),
            inline=NotifyInlineParser(hard_wrap=True),
            plugins=[table, notify_syntax],
        )

    def __call__(self, text):
        return self._markdown(translate_notify_syntax(text))


notify_email_markdown = NotifyMarkdown(NotifyEmailMarkdownRenderer(escape=False))
notify_plain_text_email_markdown = NotifyMarkdown(
    NotifyPlainTextEmailMarkdownRenderer(escape=False)
)
notify_email_preheader_markdown = NotifyMarkdown(
    NotifyEmailPreheaderMarkdownRenderer(escape=False)
)
notify_letter_preview_markdown = NotifyMarkdown(
    NotifyLetterMarkdownPreviewRenderer(escape=False)
)
