#!/usr/bin/env python3
"""Run the model judge over a human-review pack and compare it with the humans (EVAL_PLAN 2.3, judge calibration). Synthetic data.

    uv run --env-file .env python tools/judge_run.py judge --pack data/eval/review     # live: judges each output on the sheets
    uv run python tools/judge_run.py score --pack data/eval/review --out docs/review/results/judge_calibration_dev.json

`judge` reads key.json and the two rater sheets, takes the matching outputs from the run folders, calls the judge once per output
(sequentially, one request at a time on the key) and writes judged.jsonl into the pack. `score` reads the filled rater sheets and
judged.jsonl and writes the agreement per rubric item (judge against rater A, rater A against rater B) with the
usable / human-only decision. The judge never sees the truth or the system name. Prints counts and kappas only, never report text.
"""

import argparse
import asyncio
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def sheet_ids(pack: Path) -> list[str]:
    """Review ids on the rater sheets, once each, in sheet order (rater_b.csv is optional: one rater is allowed)."""
    seen: list[str] = []
    for name in ("rater_a.csv", "rater_b.csv"):
        path = pack / name
        if not path.is_file():
            continue
        with path.open(encoding="utf-8", newline="") as handle:
            seen += [row["review_id"] for row in csv.DictReader(handle)]
    return list(dict.fromkeys(seen))


def document_for(output: dict) -> dict:
    """What the judge may see of one output: report, confidence, evidence (and the listed actions for the code check)."""
    from rca.harness import review

    trace = output.get("trace") or {}
    return {
        "item_id": output["item_id"], "system": output["system"], "report": review.text_of(output),
        "confidence": output.get("confidence"), "evidence": trace.get("evidence") or [],
        "evidence_missing": bool(trace.get("evidence_missing")),
    }


async def run_judge(pack: Path, catalog: list[str] | None) -> list[dict]:
    from rca.harness import judge
    from rca.harness.schema import read_jsonl
    from rca.harness.systems.agent import make_gateway

    key = json.loads((pack / "key.json").read_text(encoding="utf-8"))
    outputs: dict[tuple[str, str], dict] = {}
    for run in {entry["run"] for entry in key.values()}:
        for output in read_jsonl(Path(run) / "items.jsonl"):
            outputs[(run, output["item_id"])] = output
    gateway = make_gateway("dev")
    judged = []
    for number, review_id in enumerate(sheet_ids(pack), start=1):
        origin = key[review_id]
        document = document_for(outputs[(origin["run"], origin["item_id"])])
        row = await judge.judge_one(gateway, document, catalog=catalog, investigation_id=f"judge-{review_id}")
        judged.append(row)
        print(f"judged {number}: invalid={row['invalid']}", flush=True)
    return judged


def score(pack: Path, out: Path) -> dict:
    from rca.harness import judge, review

    key = json.loads((pack / "key.json").read_text(encoding="utf-8"))
    judged = [json.loads(line) for line in (pack / "judged.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    human_a = review.read_labels(pack / "rater_a.csv", key, "A")
    human_b = review.read_labels(pack / "rater_b.csv", key, "B") if (pack / "rater_b.csv").is_file() else None
    wanted = {f"{r['system']}:{r['item_id']}" for r in judged}
    human_a = [r for r in human_a if r["item_id"] in wanted and r["value"] is not None]
    human_b = [r for r in human_b if r["item_id"] in wanted and r["value"] is not None] if human_b else None
    report = judge.calibration_report(judge.rows_from_judged(judged), human_a, human_b)
    report["n_outputs_judged"], report["n_invalid"] = len(judged), sum(1 for r in judged if r["invalid"])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("judge", "score"):
        step = sub.add_parser(name)
        step.add_argument("--pack", type=Path, default=ROOT / "data" / "eval" / "review")
    default_out = ROOT / "docs" / "review" / "results" / "judge_calibration_dev.json"
    sub.choices["score"].add_argument("--out", type=Path, default=default_out)
    args = parser.parse_args(argv)
    if args.command == "judge":
        judged = asyncio.run(run_judge(args.pack, catalog=None))
        (args.pack / "judged.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in judged), encoding="utf-8")
        print(f"wrote {args.pack / 'judged.jsonl'}: {len(judged)} outputs")
        return 0
    report = score(args.pack, args.out)
    for item, entry in report["judge_vs_human"].items():
        kappa = entry["kappa"]["point"]
        print(f"{item}: n={entry['n']} agreement={entry['raw_agreement']} kappa={kappa} -> {entry.get('decision')}")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
