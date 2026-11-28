#!/usr/bin/env python3
"""The one pre-registered comparison on eval_b (docs/review/EVAL_PLAN_THEIRS.md): `submitted` against the Rule-based baseline.

    uv run python tools/paired_compare_submitted.py \
        --submitted data/eval/runs_b/heldout/submitted/heldout-run-1/scored.jsonl \
        --rules ../agentic-ai-capstone/data/eval/runs_b/heldout/rules/heldout-run-1/scored.jsonl

The Rule-based rows come from the other line's eval_b run (same frozen set, same scoring policy; 0 model calls). Writes
aggregates only (no per-item rows) to docs/review/results/submitted_fresh_comparison.json. Decision rule, fixed in advance:
the claim "submitted passes more items than rules" is supported only if the lower bound of the paired 95% interval is above 0.
"""

import argparse
import json
import sys
from pathlib import Path

from rca.harness.metrics import compare_systems

ROOT = Path(__file__).resolve().parents[1]


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--submitted", type=Path, required=True)
    parser.add_argument("--rules", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "review" / "results" / "submitted_fresh_comparison.json")
    args = parser.parse_args(argv)
    ours, rules = rows(args.submitted), rows(args.rules)
    if {r["item_id"] for r in ours} != {r["item_id"] for r in rules}:
        print("the two runs do not cover the same items", file=sys.stderr)
        return 2
    results = {}
    for metric in ("passed", "abstained_correctly", "high_conf_wrong"):
        result = compare_systems(ours, rules, metric=metric)
        low = result["difference"].get("low")
        results[metric] = {**result, "lower_bound_above_0": low is not None and low > 0}
    report = {
        "data_label": "synthetic; fresh held-out set eval_b (60 incidents), one run per system",
        "systems": {"submitted": "vsihag-github/capstone, branch post-deadline-minimal (this line)",
                    "rules": "Rule-based baseline of deepak-m1shra/agentic-ai-capstone, its eval_b run"},
        "decision_rule": "primary: passed; supported only if the lower bound of the paired 95% interval is above 0",
        "primary_decision": "supported" if results["passed"]["lower_bound_above_0"] else "not supported",
        "comparisons": results,
    }
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"primary_decision": report["primary_decision"], "passed": results["passed"]["difference"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
