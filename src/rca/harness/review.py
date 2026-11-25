"""The human-review pack (EVAL_PLAN 2.5): blinded sheets for two raters, an overlap for kappa, a failure sheet. Synthetic data.

``rca eval-review-pack --run <run folder> [--run ...]`` writes, under the output folder::

    rater_a.csv, rater_b.csv   the outputs to rate (blinded: no system name, no truth); both raters share ``overlap`` of them
    failures.csv               every failed output of the system under study, with the code's pre-label, for a human to confirm
    key.json                   review id -> system, run and item (keep it away from the raters)
    README.txt                 the rubric and how to fill the sheets

A rater fills J1-J5 with 1/0 (or yes/no, pass/fail, true/false) and ``would_act`` the same way. The pack never contains the truth.
"""

import csv
import hashlib
import json
import random
import sys
from pathlib import Path

from rca.harness.judge import ITEMS, RUBRIC
from rca.harness.schema import read_jsonl

COLUMNS = ["review_id", "outcome", "ranked_causes", "confidence", "cited", "report", "evidence", *ITEMS, "would_act", "notes"]
TRUE, FALSE = {"1", "yes", "y", "true", "pass", "t"}, {"0", "no", "n", "false", "fail", "f"}


def review_id(seed: int, run: str, item_id: str) -> str:
    return hashlib.sha256(f"{seed}:{run}:{item_id}".encode()).hexdigest()[:10]


def text_of(output: dict) -> str:
    """The explanation a rater or the judge reads: the report, else the one-paragraph summary some systems keep in their trace."""
    return output.get("report") or (output.get("trace") or {}).get("summary") or ""


def collect_outputs(run_dirs: list[Path]) -> list[dict]:
    """Every output of the given runs that has an explanation to rate, with whether it passed (the flag stays off the sheets).

    An output with no text at all (a run that failed, or an abstention with no report) has nothing to grade on J1-J5, so it is
    not sampled; the failure sheet and the scored metrics still count it.
    """
    pool = []
    for run_dir in map(Path, run_dirs):
        passed = {row["item_id"]: row["passed"] for row in read_jsonl(run_dir / "scored.jsonl")}
        prelabels = {row["item_id"]: row for row in read_jsonl(run_dir / "taxonomy.jsonl")}
        for output in read_jsonl(run_dir / "items.jsonl"):
            if not text_of(output):
                continue
            pool.append({"run": run_dir.as_posix(), "system": output["system"], "item_id": output["item_id"], "output": output,
                         "passed": passed.get(output["item_id"], False), "prelabel": prelabels.get(output["item_id"])})
    return pool


def rater_row(entry: dict, seed: int) -> dict:
    output = entry["output"]
    evidence = (output.get("trace") or {}).get("evidence") or []
    ranked = "; ".join(
        f"{r['cause']}" + (f" ({r['share']:.0%})" if r.get("share") is not None else "") for r in output.get("ranked", [])
    )
    return {
        "review_id": review_id(seed, entry["run"], entry["item_id"]), "outcome": output["outcome"], "ranked_causes": ranked,
        "confidence": output.get("confidence") or "", "cited": "; ".join(output.get("cited_artifacts", [])),
        "report": text_of(output), "evidence": " | ".join(f"[{e.get('id')}] {e.get('text')}" for e in evidence),
        **{item: "" for item in ITEMS}, "would_act": "", "notes": "",
    }


def _write(path: Path, rows: list[dict], columns: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_review_pack(
    run_dirs: list[Path], out_dir: Path, *, size: int = 30, overlap: int = 10, seed: int = 1, failures_of: str | None = "agent"
) -> dict:
    """Write the pack and return what it holds. Two raters each rate ``size`` outputs; ``overlap`` of them are shared."""
    if not 0 <= overlap <= size:
        raise ValueError("overlap must be between 0 and the sheet size")
    pool = collect_outputs(run_dirs)
    shuffled = sorted(pool, key=lambda e: (e["run"], e["item_id"]))
    random.Random(f"review:{seed}").shuffle(shuffled)
    shared, rest = shuffled[:overlap], shuffled[overlap:]
    own = size - overlap
    sheets = {"rater_a": shared + rest[:own], "rater_b": shared + rest[own : 2 * own]}
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for name, entries in sheets.items():
        order = list(entries)
        random.Random(f"{name}:{seed}").shuffle(order)  # each rater sees a different order
        _write(out / f"{name}.csv", [rater_row(e, seed) for e in order], COLUMNS)
    failed = [e for e in pool if failures_of and e["system"] == failures_of and not e["passed"]]
    fail_rows = [{**rater_row(e, seed), "prelabel": (e["prelabel"] or {}).get("primary", ""),
                  "prelabel_all": " ".join((e["prelabel"] or {}).get("labels", [])), "confirmed_label": ""} for e in failed]
    _write(out / "failures.csv", fail_rows, [*COLUMNS[:7], "prelabel", "prelabel_all", "confirmed_label", "notes"])
    key = {rater_row(e, seed)["review_id"]: {"run": e["run"], "system": e["system"], "item_id": e["item_id"]} for e in pool}
    (out / "key.json").write_text(json.dumps(key, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    rubric = "\n".join(f"{k}: {v}" for k, v in RUBRIC.items())
    (out / "README.txt").write_text(
        "Human review pack (synthetic data). One row is one output. Read the columns report, confidence and evidence,\n"
        "then answer each question below with 1 (yes, the statement is true of this report) or 0 (no).\n"
        "Do not open key.json. Judge only whether the report is faithful to the evidence shown (the true cause is not given).\n"
        "Some rows are short summaries (the column holds a summary when the system wrote no full report).\n\n"
        + rubric + "\nwould_act: would an analyst act on this report as written?\n"
        "J3: if the stated confidence is High and nothing is missing, leave J3 blank (not applicable).\n"
        "J4: if the report recommends no action, mark 1. Cited column empty is normal for some systems: it is not a mark.\n",
        encoding="utf-8")
    unique = len({review_id(seed, e["run"], e["item_id"]) for sheet in sheets.values() for e in sheet})
    return {"pool": len(pool), "rater_a": len(sheets["rater_a"]), "rater_b": len(sheets["rater_b"]), "overlap": overlap,
            "unique_outputs": unique, "failures": len(failed), "shortfall": max(0, 2 * size - overlap - len(pool))}


def parse_mark(text: str) -> bool | None:
    value = (text or "").strip().lower()
    return True if value in TRUE else False if value in FALSE else None


def read_labels(sheet: Path, key: dict, rater: str) -> list[dict]:
    """A filled rater sheet as label rows for the agreement tooling; ``item_id`` is the output id ``<system>:<item_id>``."""
    rows = []
    with Path(sheet).open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            origin = key[row["review_id"]]
            for item in (*ITEMS, "would_act"):
                output_id = f"{origin['system']}:{origin['item_id']}"
                rows.append({"item_id": output_id, "item": item, "value": parse_mark(row.get(item, "")), "rater": rater})
    return rows


def main(args) -> int:
    runs = [Path(r) for r in args.runs]
    summary = write_review_pack(runs, Path(args.out), size=args.size, overlap=args.overlap, seed=args.seed)
    print(f"wrote review pack to {args.out}: {json.dumps(summary, sort_keys=True)}", file=sys.stdout)
    if summary["shortfall"]:
        print(f"warning: only {summary['pool']} outputs exist; the sheets are smaller than asked", file=sys.stderr)
    return 0
