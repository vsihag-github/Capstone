#!/usr/bin/env python3
"""A sheet for the person who confirms the failure taxonomy: one row per failed item, with the code's pre-label.

    uv run python tools/taxonomy_review_sheet.py --run data/eval/runs_b/heldout/submitted/heldout-run-1 --eval-dir eval_b

The pre-labels are computed here with the same classifier as `tools/taxonomy_counts.py`. The sheet shows the true causes so a person can
judge each pre-label, so it is written under `data/review/` (git-ignored) and is for the human reviewer only; do not paste it into
a prompt, a commit or a report. Fill `confirmed_label` (F1 to F7, F2c, or `other`) and `note`; the counts that go in
the report are the confirmed ones.
"""

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COLUMNS = ["item_id", "family", "expected_outcome", "our_outcome", "our_ranked", "true_causes", "retest", "pre_labels",
           "pre_primary", "confirmed_label", "note"]


def read(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def build_rows(items: list[dict], scored: list[dict], labels: list[dict], truth: dict) -> list[dict]:
    by_item = {row["item_id"]: row for row in items}
    by_score = {row["item_id"]: row for row in scored}
    rows = []
    for label in labels:
        item_id = label["item_id"]
        output, score = by_item.get(item_id, {}), by_score.get(item_id, {})
        row_truth = truth.get(item_id)
        rows.append({
            "item_id": item_id, "family": score.get("family", ""), "expected_outcome": score.get("expected_outcome", ""),
            "our_outcome": output.get("outcome", ""),
            "our_ranked": "; ".join(f"{c['cause']}:{c.get('confidence')}" for c in output.get("ranked", [])),
            "true_causes": "; ".join(getattr(row_truth, "causes", []) or []),
            "retest": (output.get("trace") or {}).get("retest", ""),
            "pre_labels": " ".join(label.get("labels", [])), "pre_primary": label.get("primary", ""),
            "confirmed_label": "", "note": "",
        })
    return sorted(rows, key=lambda r: (r["pre_primary"], r["item_id"]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--eval-dir", type=Path, default=ROOT / "eval_b")
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "review" / "taxonomy_review_eval_b.csv")
    args = parser.parse_args(argv)
    from rca.harness.gold import load_truth
    from rca.harness.taxonomy import classify_failure

    items, scored = read(args.run / "items.jsonl"), read(args.run / "scored.jsonl")
    truth, outputs = load_truth(args.eval_dir), {row["item_id"]: row for row in items}
    labelled = [classify_failure(outputs.get(s["item_id"], {}), truth[s["item_id"]], s) for s in scored]
    rows = build_rows(items, scored, [row for row in labelled if row["primary"] is not None], truth)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} failed items written to {args.out} (human reviewer only; git-ignored)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
