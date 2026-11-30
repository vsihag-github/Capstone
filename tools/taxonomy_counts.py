#!/usr/bin/env python3
"""Failure-taxonomy counts (F1 to F7 and the template's four classes) for stored held-out runs. Offline, no model call.

    uv run python tools/taxonomy_counts.py \\
        agent=data/eval/runs/heldout/agent/heldout-run-2 \\
        agent-no-rag=data/eval/runs/heldout/agent-no-rag/heldout-run-1 \\
        prompt=data/eval/runs/heldout/prompt/heldout-run-1 \\
        rules=data/eval/runs/heldout/rules/heldout-run-2

Each argument is ``name=run folder``. A run folder holds ``items.jsonl`` (the system outputs) and ``scored.jsonl``; when a
``rescored/scored.jsonl`` exists (the 25 Nov re-score) it is used instead. Every failed item is pre-labelled by
`rca.harness.taxonomy.classify_failure` from the system's own trace and the truth row the scorer already reads; nothing about
the truth is written out, only counts and item ids. The output (default ``docs/review/results/taxonomy_heldout.json``) is a
code pre-label: a person confirms each label before the counts are quoted as a result (docs/EVALUATION_REPORT.md section 7).
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

OUT = ROOT / "docs" / "review" / "results" / "taxonomy_heldout.json"


def scored_rows(run: Path) -> list[dict]:
    from rca.harness.schema import read_jsonl

    rescored = run / "rescored" / "scored.jsonl"
    return read_jsonl(rescored if rescored.is_file() else run / "scored.jsonl")


def summarise(outputs: dict[str, dict], scored: list[dict], truth: dict) -> dict:
    """Counts per primary F-class, per any label, and the roll-up; the ids of the items in each primary class."""
    from rca.harness.taxonomy import NAMES, PRECEDENCE, classify_failure, rollup

    rows = [classify_failure(outputs.get(s["item_id"], {}), truth[s["item_id"]], s) for s in scored]
    failures = [row for row in rows if row["primary"] is not None]
    keys = (*PRECEDENCE, "unclassified")
    counts = Counter(row["primary"] for row in failures)
    return {
        "n_items": len(rows),
        "n_failures": len(failures),
        "primary_counts": {key: counts.get(key, 0) for key in keys},
        "rollup_counts": rollup({key: counts.get(key, 0) for key in keys}),
        "any_label_counts": {key: sum(key in row["labels"] for row in failures) for key in PRECEDENCE},
        "items_by_primary": {
            key: sorted(r["item_id"] for r in failures if r["primary"] == key) for key in keys if counts.get(key)
        },
        "names": NAMES,
    }


def run_counts(runs: dict[str, Path], eval_dir: Path) -> dict:
    from rca.harness.gold import load_truth
    from rca.harness.schema import read_jsonl

    truth = load_truth(eval_dir)
    systems = {}
    for name, run in runs.items():
        outputs = {row["item_id"]: row for row in read_jsonl(run / "items.jsonl")}
        systems[name] = {"run": run.name, **summarise(outputs, scored_rows(run), truth)}
    return {
        "data_label": "synthetic; held-out runs; code pre-labels from each system's own trace, a person confirms before quoting",
        "note": "the agent's stored trace has no labeler, claim or retrieved fields, so F2, F5 and F7 cannot fire from it; "
        "an item with no cause in its trace stays unclassified",
        "systems": systems,
    }


def parse_runs(pairs: list[str]) -> dict[str, Path]:
    runs = {}
    for pair in pairs:
        name, sep, path = pair.partition("=")
        if not sep or not name or not path:
            raise SystemExit(f"expected name=run folder, got {pair!r}")
        runs[name] = Path(path)
    return runs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("runs", nargs="+", help="name=run folder")
    parser.add_argument("--eval-dir", type=Path, default=ROOT / "eval")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    runs = parse_runs(args.runs)
    missing = [str(p) for p in runs.values() if not (p / "items.jsonl").is_file()]
    if missing:
        print("no items.jsonl in: " + ", ".join(missing), file=sys.stderr)
        return 2
    result = run_counts(runs, args.eval_dir)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for name, summary in result["systems"].items():
        print(f"{name}: {summary['n_failures']} of {summary['n_items']} failed; roll-up {summary['rollup_counts']}")
    print(f"wrote {args.out} (pre-labels: a person confirms before they are quoted)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
