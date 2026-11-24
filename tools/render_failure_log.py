"""Render the small-model failure log (Markdown) from failures.jsonl: the F1 to F7 table, then the template's four classes.

Usage: python tools/render_failure_log.py [in.jsonl] [out.md]
"""

import sys
from collections import Counter
from pathlib import Path

from rca.harness.taxonomy import rollup
from rca.safety.render import failure_log_markdown, load_jsonl


def rollup_markdown(rows: list[dict]) -> str:
    """The roll-up to retrieval miss, reasoning error, tool-call error and hallucination (counts by code; empty log: no table)."""
    if not rows:
        return ""
    totals = rollup(dict(Counter(row["class"] for row in rows)))
    lines = ["", "| template class | count |", "|---|---|"]
    lines += [f"| {name} | {count} |" for name, count in totals.items() if name != "unclassified"]
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> None:
    source = Path(argv[1] if len(argv) > 1 else "data/reports/eval/failures.jsonl")
    target = Path(argv[2]) if len(argv) > 2 else None
    rows = load_jsonl(source) if source.is_file() else []
    text = failure_log_markdown(rows) + rollup_markdown(rows)
    if target:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main(sys.argv)
