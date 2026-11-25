#!/usr/bin/env python3
"""Re-score stored run folders offline (no model calls) under the current scoring code; the originals are left untouched.

    uv run python tools/rescore_run.py --split heldout data/eval/runs/heldout/agent/heldout-run-1 [more run folders ...]

Writes <run folder>/rescored/{scored.jsonl,metrics.json} and prints aggregate numbers only. Used after the 25 Nov fix that
stops an errored world (no incident detected) from counting as an abstention (docs/deviations.md).
The stored outputs are not changed.
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEYS = ("pass_rate", "abstention_precision", "abstention_recall", "high_confidence_wrong_rate")
sys.path.insert(0, str(ROOT / "src"))


def rescore(run: Path, split: str, eval_dir: Path) -> dict:
    from rca.harness import gold
    from rca.harness.run import score_and_write
    from rca.harness.schema import SystemOutput, read_jsonl

    items = gold.load_items(eval_dir, split)
    wanted = {item.item_id for item in items}
    outputs = [SystemOutput.model_validate(row) for row in read_jsonl(run / "items.jsonl") if row["item_id"] in wanted]
    out = run / "rescored"
    out.mkdir(exist_ok=True)
    return score_and_write(items, outputs, eval_dir, out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("runs", nargs="+", type=Path)
    parser.add_argument("--split", choices=("dev", "heldout"), required=True)
    parser.add_argument("--eval-dir", type=Path, default=ROOT / "eval")
    args = parser.parse_args(argv)
    for run in args.runs:
        metrics = rescore(run, args.split, args.eval_dir)
        values = {key: round(metrics[key]["point"], 3) for key in KEYS}
        print(f"{run}: " + "  ".join(f"{key} {value}" for key, value in values.items()) + f"  -> {run / 'rescored'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
