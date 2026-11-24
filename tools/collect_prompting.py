#!/usr/bin/env python3
"""Collect the prompting-strategy comparison (`prompting.json`) from the dev run folders of the single-prompt baseline.

    uv run python tools/collect_prompting.py [--runs-dir data/eval/runs] [--out data/reports/eval/prompting.json]
    uv run python tools/render_prompting_table.py data/reports/eval/prompting.json

It reads ``<runs>/dev/prompt-a|b|c/{metrics.json, items.jsonl, failure_counts.json}``, writes one strategy row each
(items, model calls,
tokens, the pass rate, outcome accuracy and top-1 recall with their intervals, the invalid-output count) and prints nothing from
a held-out folder: it never opens ``<runs>/heldout``. Every number is copied from what the harness measured; the data
are synthetic.
"""

import argparse
import json
import sys
from pathlib import Path

NAMES = {"a": "structured output + few-shot", "b": "chain of thought + self-consistency", "c": "decomposition"}
METRICS = {"pass_rate": "pass_rate", "outcome_accuracy": "outcome_accuracy", "top1_recall_single": "top1_recall_single",
           "high_confidence_wrong_rate": "high_confidence_wrong_rate"}  # fmt: skip


def interval(entry: dict | None) -> dict | None:
    if not entry or entry.get("point") is None:
        return None
    return {"value": entry["point"], "ci_low": entry["low"], "ci_high": entry["high"], "n": entry["n"]}


def collect(runs_dir: Path) -> dict:
    strategies = []
    for letter, name in NAMES.items():
        folder = Path(runs_dir) / "dev" / f"prompt-{letter}"
        metrics_file = folder / "metrics.json"
        if not metrics_file.is_file():
            continue
        metrics = json.loads(metrics_file.read_text(encoding="utf-8"))
        rows = [json.loads(x) for x in (folder / "items.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
        counts_file = folder / "failure_counts.json"
        failures = json.loads(counts_file.read_text(encoding="utf-8")) if counts_file.is_file() else {"by_kind": {}}
        shown = {key: interval(metrics.get(source)) for key, source in METRICS.items()}
        shown["invalid_output_events"] = {"value": float(sum(failures["by_kind"].values())), "n": len(rows)}
        strategies.append({
            "name": f"{letter}: {name}", "n_items": metrics["n_items"], "calls": sum(int(r.get("steps", 0)) for r in rows),
            "tokens": sum(int(r.get("prompt_tokens", 0)) + int(r.get("completion_tokens", 0)) for r in rows),
            "synthetic": True, "metrics": {k: v for k, v in shown.items() if v is not None},
        })  # fmt: skip
    return {"strategies": strategies}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs-dir", default="data/eval/runs")
    parser.add_argument("--out", default="data/reports/eval/prompting.json")
    args = parser.parse_args()
    data = collect(Path(args.runs_dir))
    if not data["strategies"]:
        print(
            "no dev run folder prompt-a, prompt-b or prompt-c found; run `rca eval-run --system prompt --strategy a` first",
            file=sys.stderr,
        )
        return 2
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {out} with {len(data['strategies'])} strategy row(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
