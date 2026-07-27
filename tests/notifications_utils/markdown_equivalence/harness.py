"""
Output-equivalence harness for the Notify markdown renderers.

Renders every case in `corpus.py` through each renderer (and, for a subset,
through the full email template pipeline) and compares the result with the
committed golden file, which pins Notify’s rendering across mistune upgrades.

The golden file has three parts:

* `cases` was generated with mistune 0.8.4 and must never change,
* `scheme_cases` records how URLs with an unsafe scheme are rendered now that
  they are no longer made into live links,
* `known_differences` records, for both mistune versions, the inputs that the
  mistune 3 migration knowingly renders differently.

Regenerate the parts that describe current behaviour with:

    poetry run python -m tests.notifications_utils.markdown_equivalence.harness

and, if you ever need to regenerate the mistune 0.8.4 side of the file, run the
same command with `--baseline` against a checkout that still uses mistune 0.8.4.
Review any diff carefully: `notifications_utils` is vendored into
notifications-admin, where these renderers drive template previews.
"""

import json
import sys
from pathlib import Path

import mistune

from notifications_utils.markdown import (
    notify_email_markdown,
    notify_email_preheader_markdown,
    notify_letter_preview_markdown,
    notify_plain_text_email_markdown,
)
from notifications_utils.template import HTMLEmailTemplate, PlainTextEmailTemplate
from tests.notifications_utils.markdown_equivalence.corpus import (
    CASES,
    KNOWN_DIFFERENCE_CASES,
    SCHEME_CASES,
)

GOLDEN_FILE = Path(__file__).parent / "golden.json"

BASELINE_MISTUNE_VERSION = "0.8.4"

RENDERERS = {
    "email_html": notify_email_markdown,
    "email_plain_text": notify_plain_text_email_markdown,
    "email_preheader": notify_email_preheader_markdown,
    "letter_preview": notify_letter_preview_markdown,
}

#: Cases that are also rendered through the full email template pipeline, which
#: is what notifications-admin previews and what recipients receive.
TEMPLATE_CASES = (
    "kitchen_sink",
    "bare_url_with_quotes",
    "link",
    "link_with_title",
    "inline_html_anchor",
    "block_quote",
    "unordered_list_star",
    "link_feed_javascript",
)

TEMPLATES = {
    "html_email_template": HTMLEmailTemplate,
    "plain_text_email_template": PlainTextEmailTemplate,
}


def _render_template(template_class, content):
    return str(
        template_class(
            {
                "content": content,
                "subject": "Subject line",
                "template_type": "email",
            }
        )
    )


def render_case(content, *, include_templates):
    rendered = {name: renderer(content) for name, renderer in RENDERERS.items()}
    if include_templates:
        for name, template_class in TEMPLATES.items():
            rendered[name] = _render_template(template_class, content)
    return rendered


def render_all(cases):
    return {
        name: render_case(content, include_templates=name in TEMPLATE_CASES)
        for name, content in cases.items()
    }


def load_golden():
    return json.loads(GOLDEN_FILE.read_text())


def _write_golden(golden):
    GOLDEN_FILE.write_text(json.dumps(golden, indent=2, sort_keys=True) + "\n")
    print(f"wrote {GOLDEN_FILE} using mistune {mistune.__version__}")


def write_baseline():
    """Record how mistune 0.8.4 rendered the corpus."""
    assert (
        mistune.__version__ == BASELINE_MISTUNE_VERSION
    ), f"the baseline must be generated with mistune {BASELINE_MISTUNE_VERSION}"
    golden = load_golden() if GOLDEN_FILE.exists() else {}
    golden["cases"] = render_all(CASES)
    golden["known_differences"] = {
        name: {BASELINE_MISTUNE_VERSION: rendered}
        for name, rendered in render_all(KNOWN_DIFFERENCE_CASES).items()
    }
    _write_golden(golden)


def write_current():
    """Record the parts of the golden file that describe current behaviour."""
    golden = load_golden()
    golden["scheme_cases"] = render_all(SCHEME_CASES)
    current = render_all(KNOWN_DIFFERENCE_CASES)
    for name, rendered in current.items():
        golden["known_differences"][name][mistune.__version__] = rendered
    golden["_mistune_version"] = mistune.__version__
    _write_golden(golden)


if __name__ == "__main__":
    if "--baseline" in sys.argv:
        write_baseline()
    else:
        write_current()
