"""
Markdown corpus used to prove that the Notify renderers produce byte-identical
output across mistune versions.

`CASES` are inputs whose rendered output must never change. `SCHEME_CASES` are
inputs containing URL schemes that Notify deliberately refuses to turn into
live links, so their output is *expected* to differ from the pre-allowlist
baseline. `KNOWN_DIFFERENCE_CASES` are the inputs where the mistune 3 migration
knowingly changed the output; the golden file records what both mistune 0.8.4
and mistune 3 produce for them.
"""

CASES = {
    # paragraphs, line breaks and whitespace
    "empty": "",
    "blank_lines_only": "\n\n\n",
    "single_paragraph": "Hello world",
    "two_lines_one_paragraph": "line one\nline two",
    "two_paragraphs": "line one\nline two\n\nnew paragraph",
    "many_newlines": "before\n\n\n\n\n\nafter",
    "leading_and_trailing_whitespace": "   padded   \n\n   more   ",
    "trailing_newline": "content\n",
    "unicode": "caf\u00e9 \u2014 na\u00efve \u2013 \u201cquoted\u201d \u2018single\u2019",
    "html_entities": "5 &amp; 6 &lt; 7 &nbsp; 8",
    "raw_ampersand_and_angle_brackets": "a & b < c > d",
    # headings
    "heading_1_with_space": "# heading",
    "heading_1_without_space": "#heading",
    "heading_2": "## inset text",
    "heading_3": "### smaller",
    "heading_6": "###### smallest",
    "heading_then_paragraph": "# heading\n\nbody text",
    "heading_with_link": "# see http://example.com",
    "heading_empty": "#",
    "setext_heading": "heading\n=======",
    # horizontal rules
    "hrule_stars": "a\n\n***\n\nb",
    "hrule_dashes": "a\n\n---\n\nb",
    "hrule_underscores": "a\n\n___\n\nb",
    # block quotes (Notify uses ^ rather than >)
    "block_quote": "^ inset text",
    "block_quote_no_space": "^inset text",
    "block_quote_multiline": "^ line one\nline two",
    "block_quote_then_paragraph": "^ inset text\n\nnormal text",
    "block_quote_two_blocks": "^ one\n\n^ two",
    "angle_bracket_is_not_a_quote": "> not inset",
    # lists
    "ordered_list": "1. one\n2. two\n3. three\n",
    "ordered_list_no_space": "1.one\n2.two\n3.three\n",
    "ordered_list_all_ones": "1. one\n1. two\n1. three\n",
    "unordered_list_star_no_space": "*one\n*two\n*three\n",
    "unordered_list_star": "* one\n* two\n* three\n",
    "unordered_list_star_two_spaces": "*  one\n*  two\n*  three\n",
    "unordered_list_dash": "- one\n- two\n- three\n",
    "unordered_list_bullet": "\u2022 one\n\u2022 two\n\u2022 three\n",
    "unordered_list_plus_is_not_a_list": "+ one\n+ two\n+ three\n",
    "list_then_paragraph": "* one\n* two\n\nafter the list",
    "paragraph_then_list": "before the list\n\n* one\n* two\n",
    "nested_list": "* one\n    * one a\n    * one b\n* two\n",
    "list_item_with_link": "* see http://example.com\n* and [Example](http://example.com)\n",
    "list_item_multiline": "* one\ncontinued\n* two\n",
    "list_with_hrule_after": "* one\n* two\n\n***\n\nafter",
    # code
    "fenced_code": '```\nprint("hello")\n```',
    "fenced_code_with_language": '```python\nprint("hello")\n```',
    "indented_code": "    print('hello')",
    "codespan": "variable called `thing`",
    "codespan_multiple": "`one` and `two`",
    # emphasis (deliberately not supported by Notify)
    "single_emphasis": "something *important*",
    "single_emphasis_underscore": "something _important_",
    "double_emphasis": "something **important**",
    "nested_emphasis": "foo ****** bar",
    "emphasis_mid_word": "before*after",
    "underscore_mid_word": "before_after",
    "strikethrough": "~~Strike~~",
    # tables (dropped by Notify)
    "table": "col | col\n----|----\nval | val\n",
    # images (dropped by Notify)
    "image": "![alt text](http://example.com/image.png)",
    "image_with_title": '![alt text](http://example.com/image.png "A title")',
    # autolinked urls
    "bare_url_http": "http://example.com",
    "bare_url_https": "https://www.example.com/",
    "bare_url_with_path_and_query": "http://example.com/blah.ext?q=a%20b%20c&order=desc#fragment",
    "bare_url_in_sentence": "this is some text with a link http://example.com in the middle",
    "bare_url_in_brackets": "this link is in brackets (http://example.com)",
    "bare_url_trailing_full_stop": "go to http://example.com.",
    "bare_url_trailing_comma": "go to http://example.com, then stop",
    "bare_url_then_paragraph": "https://example.com\n\nNext paragraph",
    "bare_url_with_placeholder": (
        "http://example.com/?token=<span class='placeholder'>((token))</span>&key=1"
    ),
    "bare_url_with_quotes": "https://example.com\"onclick=\"alert('hi')",
    "bare_url_with_apostrophes": "https://example.com\"style='text-decoration:blink'",
    "domain_without_scheme": "example.com",
    "www_without_scheme": "www.example.com",
    "ftp_url": "ftp://example.com",
    "email_address": "test@example.com",
    "mailto": "mailto:test@example.com",
    # markdown links
    "link": "[Example](http://example.com)",
    "link_with_title": '[Example](http://example.com "An example URL")',
    "link_https": "[Example](https://example.com/path?a=b)",
    "link_relative": "[Example](/relative/path)",
    "link_with_empty_text": "[](http://example.com)",
    "link_in_sentence": "please visit [our site](https://example.com) today",
    "reference_link": "[Example][ref]\n\n[ref]: http://example.com",
    "link_mailto": "[Email us](mailto:test@example.com)",
    "link_tel": "[Call us](tel:+15555550100)",
    # inline html
    "inline_html_anchor": '<a href="https://example.com">Example</a>',
    "inline_html_span": "<span class='placeholder'>((thing))</span>",
    "inline_html_script": "<script>alert('hi')</script>",
    "inline_html_img": '<img src="http://example.com/x.png">',
    "angle_autolink": "<https://example.com>",
    "angle_autolink_email": "<test@example.com>",
    # escapes and literal markers
    "escaped_angle_bracket": "\\> not inset",
    "escaped_asterisk": "\\*not a list",
    "literal_bullet_in_paragraph": "the \u2022 character mid sentence",
    "single_plus_line": "+ one",
    "ordered_list_parenthesis": "1) one\n2) two\n",
    "heading_with_trailing_hashes": "# heading #",
    "heading_with_only_spaces": "#   ",
    "code_fence_containing_markdown": (
        "```\n" "# not a heading\n" "^ not inset\n" "\u2022 not a list\n" "```"
    ),
    "block_quote_with_list": "^ one\n^ two\n\n* a\n* b\n",
    "long_line_for_plain_text": (
        "This is a very long line of text which is longer than sixty five characters "
        "so that the plain text renderer column width is exercised."
    ),
    # combinations
    "kitchen_sink": (
        "# Heading\n"
        "\n"
        "Some text with a link http://example.com and a [markdown link](https://example.com).\n"
        "\n"
        "^ inset text\n"
        "\n"
        "* one\n"
        "* two\n"
        "\n"
        "Then an ordered list:\n"
        "\n"
        "1. first\n"
        "2. second\n"
        "\n"
        "***\n"
        "\n"
        "## Subheading\n"
        "\n"
        "Final paragraph with ((personalisation)) and **not bold**.\n"
    ),
}

#: Inputs whose rendering changed with the mistune 3 migration: mistune 0.8.4
#: merged two lists separated only by a blank line into a single list of the
#: first list’s type, so the items of an ordered list following a bulleted list
#: were rendered as bullets (and vice versa). mistune 3 follows CommonMark and
#: keeps them as two lists.
KNOWN_DIFFERENCE_CASES = {
    "bullet_list_then_ordered_list": "* one\n* two\n\n1. first\n2. second\n",
    "ordered_list_then_bullet_list": "1. first\n2. second\n\n* one\n* two\n",
}

#: Inputs whose links Notify must not make live. The rendered output of these
#: cases is expected to differ from the pre-allowlist baseline.
SCHEME_CASES = {
    "link_feed_javascript": "[click](feed:javascript:alert(1))",
    "link_javascript": "[click](javascript:alert(1))",
    "link_view_source": "[click](view-source:https://example.com)",
    "link_data_html": "[click](data:text/html;base64,PHNjcmlwdD5hbGVydCgxKTwvc2NyaXB0Pg==)",
    "link_vbscript": "[click](vbscript:msgbox(1))",
    "link_jar": "[click](jar:http://example.com!/a.class)",
    "link_livescript": "[click](livescript:alert(1))",
    "link_mocha": "[click](mocha:alert(1))",
    "link_ms_its": "[click](ms-its:file.chm::/a.htm)",
    "link_mk": "[click](mk:@MSITStore:file.chm::/a.htm)",
    "link_res": "[click](res://file.dll/page.htm)",
    "link_file": "[click](file:///etc/passwd)",
    "link_uppercase_javascript": "[click](JavaScript:alert(1))",
    "link_whitespace_javascript": "[click](  javascript:alert(1))",
    "link_tab_javascript": "[click](java\tscript:alert(1))",
}
