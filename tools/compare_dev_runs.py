#!/usr/bin/env python3
"""Compare repeated dev runs of the same code: how much do results move between runs?

    uv run python tools/compare_dev_runs.py data/eval/repeat/run1 data/eval/repeat/run2 data/eval/repeat/run3

Each argument is a run folder holding `scored.jsonl` (the folder `tools/eval_run.py` wrote, or its `dev/submitted` subfolder).
Prints the pass count per run, then the incidents whose result is not the same in every run. Standard library only.
"""

import json
import sys
from pathlib import Path


def load(folder: Path) -> dict[str, dict]:
    path = folder / "scored.jsonl"
    if not path.exists():
        path = folder / "dev" / "submitted" / "scored.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {row["item_id"]: row for row in rows}


def compare(runs: list[dict[str, dict]]) -> dict:
    ids = sorted(set.intersection(*(set(run) for run in runs)))
    per_run = [sum(1 for i in ids if run[i]["passed"]) for run in runs]
    moving = []
    for i in ids:
        passed = [bool(run[i]["passed"]) for run in runs]
        top1 = [run[i].get("top1") for run in runs]
        outcome = [run[i].get("outcome") for run in runs]
        if len(set(passed)) > 1 or len(set(top1)) > 1 or len(set(outcome)) > 1:
            moving.append({"item": i, "passed": passed, "top1": top1, "outcome": outcome})
    return {"items": len(ids), "passed_per_run": per_run, "same_everywhere": len(ids) - len(moving), "moving": moving}


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    result = compare([load(Path(arg)) for arg in argv])
    n = result["items"]
    print(f"{len(argv)} runs, {n} incidents in all of them")
    print("passed per run:", ", ".join(f"{p}/{n}" for p in result["passed_per_run"]))
    print(f"identical pass result, top cause and outcome in every run: {result['same_everywhere']}/{n}")
    for row in result["moving"]:
        print(f"  {row['item']}: passed {row['passed']}  top1 {row['top1']}  outcome {row['outcome']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
