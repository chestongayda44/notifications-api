"""
Markdown snippets rendered by the equivalence harness.

Covers every construct the Notify renderers handle, plus the inputs that
motivated the custom grammar (`^` block quotes, `•` bullets, no emphasis).
Add a case here whenever markdown rendering changes; regenerate the golden
file only when a change in output is intended.
"""

CORPUS = {
    "empty": "",
    "plain_paragraph": "Hello world",
    "two_paragraphs": "First paragraph\n\nSecond paragraph",
    "single_newline": "Line one\nLine two",
    "many_newlines": "Line one\n\n\n\nLine two",
    "trailing_whitespace": "  Padded  ",
    "heading_h1": "# Heading one",
    "heading_h2": "## Heading two",
    "heading_h3": "### Heading three",
    "heading_setext": "Heading one\n===========",
    "heading_no_space": "#Heading without a space",
    "heading_in_paragraph": "Some text\n\n# Heading\n\nMore text",
    "heading_with_link": "# Heading with http://example.com",
    "hrule_dashes": "a\n\n---\n\nb",
    "hrule_asterisks": "a\n\n***\n\nb",
    "hrule_underscores": "a\n\n___\n\nb",
    "block_quote_caret": "^ Quoted text",
    "block_quote_caret_multiline": "^ Quoted text\ncontinued here",
    "block_quote_angle": "> Not a Notify quote",
    "block_quote_then_paragraph": "^ Quoted\n\nNot quoted",
    "unordered_list_asterisk": "* one\n* two\n* three",
    "unordered_list_hyphen": "- one\n- two",
    "unordered_list_bullet": "• one\n• two",
    "ordered_list": "1. one\n2. two\n3. three",
    "ordered_list_same_number": "1. one\n1. two",
    "list_with_paragraph": "Intro\n\n* one\n* two\n\nOutro",
    "nested_list": "* one\n  * nested\n* two",
    "list_item_with_link": "* [Example](http://example.com)",
    "list_immediately_after_text": "Intro\n* one\n* two",
    "plus_list": "+ one\n+ two",
    "link": "[Example](http://example.com)",
    "link_with_title": '[Example](http://example.com "An example URL")',
    "link_https": "[Example](https://example.com)",
    "link_relative": "[Example](/relative/path)",
    "link_mailto": "[Email](mailto:test@example.com)",
    "link_empty_text": "[](http://example.com)",
    "link_with_query": "[Example](http://example.com/?token=abc&x=1)",
    "link_with_parens": "[Example](http://example.com/foo_(bar))",
    "link_javascript": "[Click](javascript:alert(1))",
    "link_vbscript": "[Click](vbscript:msgbox(1))",
    "link_data": "[Click](data:text/html,<script>alert(1)</script>)",
    "link_feed_chained": "[Click](feed:javascript:alert(1))",
    "link_view_source": "[Click](view-source:http://example.com)",
    "link_jar": "[Click](jar:http://example.com!/a)",
    "link_entity_escaped_scheme": "[Click](JaVaScRiPt&#58;alert(1))",
    "link_quote_in_url": '[Click](https://example.com"onclick="alert(1))',
    "autolink_http": "http://example.com",
    "autolink_https": "https://example.com",
    "autolink_in_sentence": "Go to http://example.com now",
    "autolink_trailing_full_stop": "Go to http://example.com.",
    "autolink_in_parens": "(http://example.com)",
    "autolink_with_path": "http://example.com/a/b?c=d#e",
    "autolink_angle_brackets": "<http://example.com>",
    "autolink_email": "<test@example.com>",
    "bare_email": "test@example.com",
    "image": "![alt text](http://example.com/image.png)",
    "image_no_alt": "![](http://example.com/image.png)",
    "emphasis_single": "*emphasis*",
    "emphasis_double": "**strong**",
    "emphasis_nested": "foo ****** bar",
    "emphasis_underscore": "_emphasis_",
    "strikethrough": "~~Strike~~",
    "inline_code": "`code`",
    "code_block_indented": "    print('hello')",
    "code_block_fenced": "```\nprint('hello')\n```",
    "table": "| a | b |\n| - | - |\n| 1 | 2 |",
    "inline_html": "<b>bold</b>",
    "inline_html_script": "<script>alert(1)</script>",
    "inline_html_img_onerror": '<img src=x onerror="alert(1)">',
    "html_entities": "&amp; &lt; &gt; &nbsp;",
    "ampersand": "Fish & chips",
    "angle_brackets": "1 < 2 > 0",
    "quotes": "\"double\" and 'single'",
    "backslash_escape": r"\*not emphasis\*",
    "unicode": "Ünïcödé — em dash … ellipsis",
    "placeholder": "Hello ((name))",
    "footnote_reference": "Text with a footnote[^1]\n\n[^1]: The footnote",
    "reference_link": "[Example][ref]\n\n[ref]: http://example.com",
    "mixed_document": (
        "# Title\n"
        "\n"
        "Intro paragraph with http://example.com and [a link](https://example.gov).\n"
        "\n"
        "^ A quote\n"
        "\n"
        "* bullet one\n"
        "* bullet two\n"
        "\n"
        "1. first\n"
        "2. second\n"
        "\n"
        "---\n"
        "\n"
        "Closing paragraph.\n"
    ),
}
