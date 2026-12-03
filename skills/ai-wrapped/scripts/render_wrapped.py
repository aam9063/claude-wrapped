#!/usr/bin/env python3
"""
Render a wrapped.json deck into a single self-contained HTML page (stories-style, works offline).

Usage:
  python3 render_wrapped.py wrapped.json claude-wrapped-2026.html
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "..", "assets", "wrapped_template.html")
PLACEHOLDER = "/*__WRAPPED_DATA__*/null"
KINDS = {"intro", "stat", "statement", "mosaic", "list", "bars", "months", "hours", "archetype", "text", "quote", "summary"}


def validate(deck):
    problems = []
    slides = deck.get("slides")
    if not isinstance(slides, list) or not slides:
        return ["'slides' must be a non-empty list"]
    for i, s in enumerate(slides):
        k = s.get("kind")
        if k not in KINDS:
            problems.append(f"slide {i}: unknown kind {k!r} (use one of {sorted(KINDS)})")
        blob = json.dumps(s, ensure_ascii=False)
        if "TODO" in blob:
            problems.append(f"slide {i} ({k}): still contains TODO placeholder text")
    return problems


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    src, dst = sys.argv[1], sys.argv[2]
    with open(src, encoding="utf-8") as f:
        deck = json.load(f)
    problems = validate(deck)
    if problems:
        print("Deck problems:\n  - " + "\n  - ".join(problems), file=sys.stderr)
        if any("unknown kind" in p or "non-empty" in p for p in problems):
            sys.exit(1)
    with open(TEMPLATE, encoding="utf-8") as f:
        html = f.read()
    payload = json.dumps(deck, ensure_ascii=False).replace("</", "<\\/")
    html = html.replace(PLACEHOLDER, payload, 1)
    with open(dst, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Wrapped page → {dst} ({len(deck['slides'])} slides)")


if __name__ == "__main__":
    main()
