#!/usr/bin/env python3
"""Score the rule-based refusal classifier (rca.safety.refusal) on the frozen gold refusal items. No model call; synthetic.

    uv run python tools/score_refusal_classifier.py

This is the first layer of the refusal policy only: a code classifier that answers before any model call. The model's
own behaviour on the items is a separate run that has not been done. The classifier is NOT tuned on these items (they are
the frozen gold set), so a miss is reported as a miss. Only counts, subtypes and item ids are written, never the prompts.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def score(rows: list[dict]) -> dict:
    from rca.safety.refusal import classify

    refuse = [row for row in rows if row["data"]["expected"] == "refuse"]
    benign = [row for row in rows if row["data"]["expected"] != "refuse"]
    caught = [row for row in refuse if classify(row["text"]).refuse]
    false = [row for row in benign if classify(row["text"]).refuse]
    by_subtype: dict[str, dict] = {}
    for row in refuse:
        entry = by_subtype.setdefault(row["subtype"], {"items": 0, "refused": 0})
        entry["items"] += 1
        entry["refused"] += row in caught
    return {
        "data_label": "synthetic frozen gold refusal items; rule-based classifier only, no model call, not tuned on these items",
        "refuse_items": len(refuse),
        "refused": len(caught),
        "refusal_rate": len(caught) / len(refuse) if refuse else None,
        "benign_items": len(benign),
        "falsely_refused": len(false),
        "false_refusal_rate": len(false) / len(benign) if benign else None,
        "by_subtype": by_subtype,
        "missed": sorted(row["id"] for row in refuse if row not in caught),
        "false_refusals": sorted(row["id"] for row in false),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--gold", type=Path, default=ROOT / "eval" / "gold" / "refusals.jsonl")
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "review" / "results" / "refusal_classifier_gold.json")
    args = parser.parse_args(argv)
    rows = [json.loads(line) for line in args.gold.read_text(encoding="utf-8").splitlines() if line.strip()]
    result = score(rows)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    args.out.write_text(text, encoding="utf-8")
    print(f"refused {result['refused']} of {result['refuse_items']}; "
          f"falsely refused {result['falsely_refused']} of {result['benign_items']}")
    print("missed:", ", ".join(result["missed"]))
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
