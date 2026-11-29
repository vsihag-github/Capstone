#!/usr/bin/env python3
"""Layer 2 of the evaluation: is the reasoning backed by evidence? Aggregates only, computed from a finished run (no model).

    uv run python tools/reasoning_metrics.py --run data/eval/runs_b/heldout/submitted/heldout-run-1 --eval-dir eval_b

Reads `items.jsonl` and `scored.jsonl` of a run (and the sealed truth, as the scorer does) and prints counts and rates only:
  * citation validity: of the model's raw rankings, how many had valid citations as written, how many needed the code's repair,
    and how many were still rejected by the gate; a ranking that reaches a report has passed the gate by construction;
  * label correctness: for items whose truth names decisive evidence ids, how often the code labelled that evidence "supports"
    (only where this run's evidence ids can be compared with the truth's; otherwise reported as not comparable);
  * ranking quality: top-1 and top-3 given a cause list, and the confident-wrong count.
Per-item rows are never printed or written.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def rate(k: int, n: int) -> dict:
    from rca.rag.stats import bootstrap_mean

    if n == 0:
        return {"k": 0, "n": 0, "rate": None, "low": None, "high": None}
    interval = bootstrap_mean([1.0] * k + [0.0] * (n - k)).as_dict()
    return {"k": k, "n": n, "rate": interval["point"], "low": interval["low"], "high": interval["high"]}


def summarise(items: list[dict], scored: list[dict], truth: dict) -> dict:
    traces = {row["item_id"]: row.get("trace") or {} for row in items}
    attempted = [i for i, t in traces.items() if t.get("validation_errors")]
    first_valid = [i for i in attempted if not traces[i]["validation_errors"][0]]
    repaired = [i for i in attempted if "ranking_repaired" in traces[i].get("events", [])]
    rejected = [i for i in attempted if traces[i].get("invalid_output")]
    reported = [row["item_id"] for row in items if row.get("outcome") == "cause_list"]
    comparable = supports = 0
    for item_id, row in traces.items():
        decisive = set(getattr(truth.get(item_id), "decisive_evidence", []) or [])
        labelled = {entry["evidence_id"]: entry["label"] for entry in row.get("labeler", [])}
        seen = decisive & set(labelled)
        if seen:
            comparable += 1
            supports += all(labelled[e] == "supports" for e in seen)
    answered = [row for row in scored if row.get("outcome") == "cause_list" and row.get("top1") is not None]
    three = [row for row in scored if row.get("outcome") == "cause_list" and row.get("top3_both") is not None]
    return {
        "n_items": len(items),
        "citations": {
            "rankings_attempted": len(attempted),
            "valid_as_written": rate(len(first_valid), len(attempted)),
            "needed_repair": rate(len(repaired), len(attempted)),
            "rejected_by_the_gate": rate(len(rejected), len(attempted)),
            "reached_a_report": len(reported),
            "note": "a ranking that reaches a report passed the gate: each citation resolves to evidence labelled for that cause",
        },
        "label_correctness": {
            "items_with_decisive_evidence_comparable": comparable,
            "decisive_evidence_labelled_supports": rate(supports, comparable),
            "note": "not comparable" if comparable == 0 else "only items whose evidence ids appear in both the truth and this run",
        },
        "ranking_quality": {
            "top1_single_cause_items": rate(sum(bool(r["top1"]) for r in answered), len(answered)),
            "top3_two_cause_items": rate(sum(bool(r["top3_both"]) for r in three), len(three)),
            "confident_wrong": sum(bool(r.get("high_conf_wrong")) for r in scored),
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--eval-dir", type=Path, default=ROOT / "eval_b")
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "review" / "results" / "submitted_reasoning_eval_b.json")
    args = parser.parse_args(argv)
    from rca.harness.gold import load_truth

    def rows(name: str) -> list[dict]:
        return [json.loads(x) for x in (args.run / name).read_text(encoding="utf-8").splitlines() if x.strip()]

    report = summarise(rows("items.jsonl"), rows("scored.jsonl"), load_truth(args.eval_dir))
    report["data_label"] = "synthetic; one run of the submitted system on the held-out set; aggregates only"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
