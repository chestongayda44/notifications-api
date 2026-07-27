import re
from itertools import count

import mistune

from notifications_utils import MAGIC_SEQUENCE, magic_sequence_regex
from notifications_utils.formatters import create_sanitised_html_for_url

LINK_STYLE = "word-wrap: break-word; color: #1D70B8;"

# Notify’s markdown dialect differs from commonmark: `^` starts a block quote
# (`>` is literal text), `•` is a bullet, `+` is not, and emphasis/code markers
# are shown as typed. The first three are handled by rewriting the source into
# commonmark before parsing; the last by dropping inline rules below.
angle_bracket_quote = re.compile(r"^( {0,3})(>)", flags=re.M)
caret_quote = re.compile(r"^( {0,3})\^[ \t]?", flags=re.M)
bullet_marker = re.compile(r"^( *)•", flags=re.M)
plus_marker = re.compile(r"^( {0,3})(\+)(?=[ \t])", flags=re.M)
heading_without_space = re.compile(r"^( {0,3})(#{1,6})(?=[^\s#])", flags=re.M)
list_marker_without_space = re.compile(r"^( *)(\*|\d{1,9}\.)(?=[^\s*\-_=])", flags=re.M)
list_line = re.compile(r"^( *)([*\-•]|\d{1,9}\.)([ \t]+)(?=\S)")

# 0.8.4 left existing entities alone rather than escaping their ampersand,
# and never escaped quotes in text
lone_ampersand = re.compile(r"&(?!#?\w+;)")

# 0.8.4 only autolinked bare http(s) URLs, and stopped before trailing punctuation
BARE_URL_PATTERN = r"""https?:\/\/[^\s<]+[^<.,:"')\]\s]"""


def isolate_plus_lines(text):
    """
    A `+` line is not a bullet, and it interrupts the paragraph it sits in, so
    each one becomes a paragraph of its own.
    """
    lines = text.split("\n")
    isolated = []

    for index, line in enumerate(lines):
        starts_with_plus = bool(plus_marker.match(line))
        follows_plus = index and bool(plus_marker.match(lines[index - 1]))

        if (starts_with_plus or follows_plus) and isolated and isolated[-1].strip():
            isolated.append("")

        isolated.append(line)

    return "\n".join(isolated)


def align_nested_list_markers(text):
    """
    Any indent used to mark a sub-list, and commonmark wants the marker to line
    up with the parent item’s content.
    """
    lines = text.split("\n")
    aligned = []
    content_column = 0

    for line in lines:
        marker = list_line.match(line)

        if not marker:
            if not line.strip():
                content_column = 0
            aligned.append(line)
            continue

        indent = len(marker.group(1))

        if indent == 0:
            content_column = len(marker.group(2)) + len(marker.group(3))
            aligned.append(line)
        elif indent < content_column:
            aligned.append(" " * content_column + line.lstrip())
        else:
            aligned.append(line)

    return "\n".join(aligned)


def notify_dialect_to_commonmark(text):
    text = angle_bracket_quote.sub(r"\1\\\2", text)
    text = caret_quote.sub(r"\1> ", text)
    text = isolate_plus_lines(text)
    text = plus_marker.sub(r"\1\\\2", text)
    text = list_marker_without_space.sub(r"\1\2 ", text)
    text = bullet_marker.sub(r"\1*", text)
    text = heading_without_space.sub(r"\1\2 ", text)
    text = align_nested_list_markers(text)
    return text


def escape_html(text):
    return lone_ampersand.sub("&amp;", text).replace("<", "&lt;").replace(">", "&gt;")


def parse_bare_url(inline, match, state):
    state.append_token({"type": "bare_url", "raw": match.group(0)})
    return match.end()


def bare_url_plugin(markdown):
    markdown.inline.register("bare_url", BARE_URL_PATTERN, parse_bare_url)


class NotifyInlineParser(mistune.InlineParser):
    """
    Keeps `<https://example.com>` and `<someone@example.com>` distinguishable
    from an inline link, which the renderers present differently.
    """

    def _add_auto_link(self, url, text, state):
        state.append_token(
            {
                "type": "autolink",
                "raw": text,
                "attrs": {"is_email": url.startswith("mailto:")},
            }
        )


class NotifyLetterMarkdownPreviewRenderer(mistune.HTMLRenderer):
    def __init__(self):
        super().__init__(escape=False)

    def text(self, text):
        return escape_html(text)

    def block_code(self, code, info=None):
        return code.rstrip("\n")

    def block_html(self, html):
        return html.rstrip("\n")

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

    def footnote_ref(self, key, index):
        return ""

    def footnotes(self, text):
        return text

    def footnote_item(self, text, key, index):
        return text

    def block_quote(self, text):
        return text

    def heading(self, text, level, **attrs):
        if level == 1:
            return "<h2>{}</h2>\n".format(text)
        return self.paragraph(text)

    def thematic_break(self):
        return '<div class="page-break">&nbsp;</div>'

    def paragraph(self, text):
        if text.strip():
            return "<p>{}</p>".format(text)
        return ""

    def block_text(self, text):
        return text

    def bare_url(self, url):
        return self.autolink(url)

    def autolink(self, link, is_email=False):
        return "<strong>{}</strong>".format(
            link.replace("http://", "").replace("https://", "")
        )

    def image(self, text, url, title=None):
        return ""

    def linebreak(self):
        return "<br>"

    def softbreak(self):
        return self.linebreak()

    def blank_line(self):
        return ""

    def list(self, text, ordered, **attrs):
        return "<{tag}>\n{text}</{tag}>\n".format(
            tag="ol" if ordered else "ul", text=text
        )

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


def create_notify_markdown(renderer, hard_wrap=True):
    markdown = mistune.Markdown(
        renderer=renderer,
        inline=NotifyInlineParser(hard_wrap=hard_wrap),
        plugins=[
            mistune.import_plugin("table"),
            mistune.import_plugin("footnotes"),
            bare_url_plugin,
        ],
    )
    # emphasis and code markers are shown as typed, as they were before
    markdown.inline.rules = [
        rule for rule in markdown.inline.rules if rule not in ("emphasis", "codespan")
    ]

    def render(text):
        return markdown(notify_dialect_to_commonmark(text))

    return render


notify_email_markdown = create_notify_markdown(NotifyEmailMarkdownRenderer())
notify_plain_text_email_markdown = create_notify_markdown(
    NotifyPlainTextEmailMarkdownRenderer()
)
notify_email_preheader_markdown = create_notify_markdown(
    NotifyEmailPreheaderMarkdownRenderer()
)
notify_letter_preview_markdown = create_notify_markdown(
    NotifyLetterMarkdownPreviewRenderer()
)
