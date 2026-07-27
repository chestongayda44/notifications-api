"""
Output-equivalence harness for the Notify markdown renderers.

Renders every snippet in corpus.py through all four renderers and compares the
result against golden.json, which was captured on mistune 0.8.4 before the 3.x
migration. Any difference is a change in what recipients see.

    poetry run python scripts/markdown_equivalence/check.py           # compare
    poetry run python scripts/markdown_equivalence/check.py --write   # re-record

Exits non-zero on any mismatch.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from notifications_utils.markdown import (  # noqa: E402
    notify_email_markdown,
    notify_email_preheader_markdown,
    notify_letter_preview_markdown,
    notify_plain_text_email_markdown,
)
from scripts.markdown_equivalence.corpus import CORPUS  # noqa: E402

GOLDEN_PATH = os.path.join(os.path.dirname(__file__), "golden.json")

RENDERERS = {
    "email": notify_email_markdown,
    "plain_text_email": notify_plain_text_email_markdown,
    "email_preheader": notify_email_preheader_markdown,
    "letter_preview": notify_letter_preview_markdown,
}


def render_corpus():
    return {
        f"{renderer_name}/{case_name}": renderer(markdown)
        for renderer_name, renderer in RENDERERS.items()
        for case_name, markdown in CORPUS.items()
    }


def write_golden():
    with open(GOLDEN_PATH, "w") as golden_file:
        json.dump(render_corpus(), golden_file, indent=2, sort_keys=True)
        golden_file.write("\n")
    print(f"Wrote {GOLDEN_PATH}")


def compare():
    with open(GOLDEN_PATH) as golden_file:
        golden = json.load(golden_file)

    rendered = render_corpus()

    missing = sorted(set(golden) - set(rendered))
    added = sorted(set(rendered) - set(golden))
    changed = sorted(
        key for key in set(golden) & set(rendered) if golden[key] != rendered[key]
    )

    for key in missing:
        print(f"MISSING {key}")
    for key in added:
        print(f"NEW     {key} -> {rendered[key]!r}")
    for key in changed:
        print(f"CHANGED {key}")
        print(f"  0.8.4:   {golden[key]!r}")
        print(f"  current: {rendered[key]!r}")

    total = len(golden)
    print(
        f"\n{total - len(changed) - len(missing)}/{total} identical, "
        f"{len(changed)} changed, {len(missing)} missing, {len(added)} new"
    )

    return not (missing or changed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write",
        action="store_true",
        help="re-record golden.json instead of comparing against it",
    )
    arguments = parser.parse_args()

    if arguments.write:
        write_golden()
        return 0

    return 0 if compare() else 1


if __name__ == "__main__":
    sys.exit(main())
