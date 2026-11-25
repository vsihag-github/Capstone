#!/usr/bin/env python3
"""Paired comparisons for the three declared claims, from the re-scored held-out rows (offline, no model, aggregates only).

    uv run python tools/paired_compare.py

Reads <run>/rescored/scored.jsonl (made by tools/rescore_run.py) for the five held-out runs. For each comparison it prints the number
of paired items, how many differ, the difference with its bootstrap interval and the exact McNemar p-value. A claim "A beats B" needs
the lower bound of the difference above 0 (EVAL_PLAN 2.4). Per-item rows are never written out: only aggregates go to the JSON
(docs/review/results/paired_comparisons.json).
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
RUNS = {
    "rules": "rules/heldout-run-2",
    "prompt": "prompt/heldout-run-1",
    "agent_run1": "agent/heldout-run-1",
    "agent": "agent/heldout-run-2",
    "agent_no_rag": "agent-no-rag/heldout-run-1",
}
COMPARISONS = (  # (claim, first, second, metric)
    ("H1 top-1 recall, agent vs rules", "agent", "rules", "top1"),
    ("H1 top-1 recall, agent vs prompt", "agent", "prompt", "top1"),
    ("H1 pass rate, agent vs rules", "agent", "rules", "passed"),
    ("H1 pass rate, agent vs prompt", "agent", "prompt", "passed"),
    ("H2 pass rate, agent (retrieval) vs agent without retrieval", "agent", "agent_no_rag", "passed"),
    ("H2 top-1 recall, agent (retrieval) vs agent without retrieval", "agent", "agent_no_rag", "top1"),
    ("H2 run 2 vs run 1 of the agent, pass rate", "agent", "agent_run1", "passed"),
    ("H3 abstained correctly, agent vs prompt", "agent", "prompt", "abstained_correctly"),
    ("H3 abstained correctly, agent vs rules", "agent", "rules", "abstained_correctly"),
    ("high-confidence-wrong, agent vs prompt", "agent", "prompt", "high_conf_wrong"),
)


def load(root: Path) -> dict[str, list[dict]]:
    rows = {}
    for name, folder in RUNS.items():
        path = root / folder / "rescored" / "scored.jsonl"
        rows[name] = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return rows


def compare_all(rows: dict[str, list[dict]]) -> list[dict]:
    from rca.harness.metrics import compare_systems

    results = []
    for label, first, second, metric in COMPARISONS:
        result = compare_systems(rows[first], rows[second], metric=metric)
        other = {row["item_id"]: row for row in rows[second]}
        differing = sum(1 for row in rows[first] if row["item_id"] in other and row[metric] != other[row["item_id"]][metric])
        results.append({"comparison": label, **result, "items_that_differ": differing})
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs-dir", type=Path, default=ROOT / "data" / "eval" / "runs" / "heldout")
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "review" / "results" / "paired_comparisons.json")
    args = parser.parse_args(argv)
    results = compare_all(load(args.runs_dir))
    for entry in results:
        diff = entry["difference"]
        low, high = diff.get("low"), diff.get("high")
        interval = "n/a" if low is None else f"[{low:+.2f}, {high:+.2f}]"
        point = "n/a" if diff.get("point") is None else f"{diff['point']:+.3f}"
        print(
            f"{entry['comparison']}: pairs {entry['n_pairs']}, differ {entry['items_that_differ']}, "
            f"difference {point} {interval}, McNemar p {entry['mcnemar'].get('p_value')}"
        )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    report = {"data_label": "synthetic; 60 held-out incidents", "comparisons": results}
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
