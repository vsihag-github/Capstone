#!/usr/bin/env python3
"""Copy a held-out run's aggregate results into docs/review/results/ with the item-level rows removed, and check nothing leaks.

    uv run python tools/publish_results.py --run data/eval/runs_b/heldout/submitted/heldout-run-1 --name submitted_eval_b

Writes `<name>_metrics.json` (the run's metrics without `policy.shares.per_item`, which carry truth-derived spreads per item) and
strips `items_by_primary` (item ids per failure class) from `submitted_taxonomy_eval_b.json`. It then scans every file it wrote
for held-out item ids (GB-nn, GH-nn) and fails if one remains. Per-item rows stay in the git-ignored `data/` folder.
"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "docs" / "review" / "results"
ITEM_ID = re.compile(r"\b(GB|GH)-\d{2}\b")
DROP_KEYS = {"per_item", "items_by_primary"}


def strip(value):
    """The same structure without any key in DROP_KEYS, at any depth."""
    if isinstance(value, dict):
        return {k: strip(v) for k, v in value.items() if k not in DROP_KEYS}
    if isinstance(value, list):
        return [strip(v) for v in value]
    return value


def leaks(path: Path) -> list[str]:
    return sorted(set(m.group(0) for m in ITEM_ID.finditer(path.read_text(encoding="utf-8"))))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--name", default="submitted_eval_b")
    parser.add_argument("--results", type=Path, default=RESULTS)
    args = parser.parse_args(argv)
    written = []
    source = json.loads((args.run / "metrics.json").read_text(encoding="utf-8"))
    target = args.results / f"{args.name}_metrics.json"
    args.results.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(strip(source), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    written.append(target)
    taxonomy = args.results / "submitted_taxonomy_eval_b.json"
    if taxonomy.is_file():
        taxonomy.write_text(json.dumps(strip(json.loads(taxonomy.read_text(encoding="utf-8"))), indent=2, sort_keys=True) + "\n",
                            encoding="utf-8")
        written.append(taxonomy)
    for extra in ("submitted_reasoning_eval_b.json", "submitted_fresh_comparison.json", "submitted_retrieval_eval.json"):
        if (args.results / extra).is_file():
            written.append(args.results / extra)
    bad = {path.name: found for path in written if (found := leaks(path))}
    if bad:
        print(f"item ids remain in: {bad}", file=sys.stderr)
        return 1
    print("clean, no held-out item ids in: " + ", ".join(path.name for path in written))
    return 0


if __name__ == "__main__":
    sys.exit(main())
