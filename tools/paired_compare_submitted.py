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
    shas = {}
    for name, path in (("submitted", args.submitted), ("rules", args.rules)):
        metrics = path.with_name("metrics.json")
        data = json.loads(metrics.read_text(encoding="utf-8")) if metrics.is_file() else {}
        shas[name] = (data.get("policy") or {}).get("policy_sha256") or data.get("policy_sha256")
    if shas["submitted"] is None or shas["submitted"] != shas["rules"]:
        print(f"the two runs were not scored under the same policy (policy_sha256: {shas}); re-score or fix before comparing",
              file=sys.stderr)
        return 2
    items = path_items = args.submitted.with_name("items.jsonl")
    failed = {r["item_id"] for r in rows(items) if (r.get("trace") or {}).get("model_failure")} if path_items.is_file() else set()
    # Secondary row: an item where the model failed (endpoint down, budget out, ranking rejected twice) is not a pass, even when
    # the gold answer was "inconclusive" and the report happened to say so.
    ours_strict = [{**r, "passed_strict": bool(r["passed"]) and r["item_id"] not in failed} for r in ours]
    if {r["item_id"] for r in ours} != {r["item_id"] for r in rules}:
        print("the two runs do not cover the same items", file=sys.stderr)
        return 2
    results = {}
    for metric in ("passed", "abstained_correctly", "high_conf_wrong"):
        result = compare_systems(ours, rules, metric=metric)
        low = result["difference"].get("low")
        results[metric] = {**result, "lower_bound_above_0": low is not None and low > 0}
    strict = compare_systems(ours_strict, [{**r, "passed_strict": r["passed"]} for r in rules], metric="passed_strict")
    results["passed_model_failure_as_fail"] = {**strict, "lower_bound_above_0": (strict["difference"].get("low") or 0) > 0,
                                               "n_model_failure_items": len(failed)}
    low, high = results["passed"]["difference"].get("low"), results["passed"]["difference"].get("high")
    decision = "not supported"
    if low is not None and low > 0:
        decision = "supported"
    elif high is not None and high < 0:
        decision = "rules better"
    report = {
        "data_label": "synthetic; fresh held-out set eval_b (60 incidents), one run per system",
        "systems": {"submitted": "vsihag-github/Capstone, branch evals_langfuse_submission (this line)",
                    "rules": "Rule-based baseline of deepak-m1shra/agentic-ai-capstone, its eval_b run"},
        "decision_rule": ("primary: passed. Supported if the lower bound of the paired 95% interval is above 0; rules better if "
                          "the upper bound is below 0; otherwise not supported"),
        "primary_decision": decision,
        "comparisons": results,
    }
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"primary_decision": report["primary_decision"], "passed": results["passed"]["difference"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
