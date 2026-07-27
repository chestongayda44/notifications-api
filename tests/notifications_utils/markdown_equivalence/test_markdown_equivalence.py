import re

import pytest

from notifications_utils.formatters import is_safe_url
from tests.notifications_utils.markdown_equivalence.corpus import (
    CASES,
    KNOWN_DIFFERENCE_CASES,
    SCHEME_CASES,
)
from tests.notifications_utils.markdown_equivalence.harness import (
    BASELINE_MISTUNE_VERSION,
    TEMPLATE_CASES,
    load_golden,
    render_case,
)

GOLDEN = load_golden()

HREF_OR_SRC = re.compile(r"(?:href|src)=\"([^\"]*)\"")


def _render(case_name, content):
    return render_case(content, include_templates=case_name in TEMPLATE_CASES)


@pytest.mark.parametrize("case_name", sorted(CASES))
def test_rendering_is_unchanged_since_mistune_0_8_4(case_name):
    assert _render(case_name, CASES[case_name]) == GOLDEN["cases"][case_name]


@pytest.mark.parametrize("case_name", sorted(KNOWN_DIFFERENCE_CASES))
def test_known_differences_are_the_documented_ones(case_name):
    golden = GOLDEN["known_differences"][case_name]
    rendered = _render(case_name, KNOWN_DIFFERENCE_CASES[case_name])
    assert rendered == golden[GOLDEN["_mistune_version"]]
    assert rendered != golden[BASELINE_MISTUNE_VERSION]


@pytest.mark.parametrize("case_name", sorted(SCHEME_CASES))
def test_urls_with_an_unsafe_scheme_are_not_rendered_as_links(case_name):
    rendered = _render(case_name, SCHEME_CASES[case_name])

    assert rendered == GOLDEN["scheme_cases"][case_name]

    for output in rendered.values():
        for url in HREF_OR_SRC.findall(output):
            assert is_safe_url(url), f"{case_name} rendered a link to {url}"


def test_the_feed_javascript_link_from_cve_2026_59929_is_not_live():
    rendered = _render("link_feed_javascript", "[click](feed:javascript:alert(1))")

    assert rendered["email_html"] == (
        '<p style="Margin: 0 0 20px 0; font-size: 19px; line-height: 25px; color: #0B0C0C;">'
        "click"
        "</p>"
    )
    assert "feed:javascript" not in rendered["email_html"]
    assert "href" not in rendered["email_html"]
    assert "href" not in rendered["letter_preview"]
    assert "feed:javascript:alert(1)" not in rendered["html_email_template"]


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("http://example.com", True),
        ("https://example.com", True),
        ("mailto:test@example.com", True),
        ("tel:+15555550100", True),
        ("/relative/path", True),
        ("example.com:8080/path", True),
        ("feed:javascript:alert(1)", False),
        ("javascript:alert(1)", False),
        ("JavaScript:alert(1)", False),
        ("  javascript:alert(1)", False),
        ("java\tscript:alert(1)", False),
        ("%6Aavascript:alert(1)", False),
        ("&#106;avascript:alert(1)", False),
        ("view-source:https://example.com", False),
        ("data:text/html;base64,PHNjcmlwdD4=", False),
        ("vbscript:msgbox(1)", False),
        ("jar:http://example.com!/a.class", False),
        ("livescript:alert(1)", False),
        ("mocha:alert(1)", False),
        ("ms-its:file.chm::/a.htm", False),
        ("mk:@MSITStore:file.chm::/a.htm", False),
        ("res://file.dll/page.htm", False),
        ("file:///etc/passwd", False),
    ],
)
def test_is_safe_url(url, expected):
    assert is_safe_url(url) is expected
