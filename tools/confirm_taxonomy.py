#!/usr/bin/env python3
"""A person confirms the code's failure-taxonomy pre-labels, one failed item at a time. Offline, no model call. Synthetic data.

    uv run python tools/confirm_taxonomy.py [--run data/eval/runs/heldout/agent/heldout-run-2] [--system agent]

For every failed item of the run the screen shows the family, what was expected, what the system answered and the code's
pre-label. Press Enter to accept the pre-label, or type a class: F1 wrong tool or plan, F2 misread evidence, F2c context
lost, F3 wrong ranking or attribution, F4 invalid output, F5 unsupported claim, F6 budget or loop, F7 retrieval miss,
D no incident was detected (not a system error), X none of these. `s` skips, `q` saves and quits. A rerun continues where
you stopped. Output: docs/review/results/taxonomy_confirmed.json (item ids, classes and counts only; the roll-up is the
template's four classes).
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
OUT = ROOT / "docs" / "review" / "results" / "taxonomy_confirmed.json"
VALID = ("F1", "F2", "F2C", "F3", "F4", "F5", "F6", "F7", "D", "X")


def normalise(text: str) -> str | None:
    """A valid class code (F2c in any case), or None."""
    code = text.strip().upper()
    return {"F2C": "F2c"}.get(code, code) if code in VALID else None


def review_items(entries: list[dict], done: dict[str, str], ask) -> dict[str, str]:
    """Walk the entries not yet confirmed; return item id -> class. ``ask`` shows a prompt and returns the typed line."""
    confirmed = dict(done)
    for number, entry in enumerate(entries, start=1):
        if entry["item_id"] in confirmed:
            continue
        pre = entry["prelabel"] or "unclassified"
        while True:
            line = ask(entry, number, len(entries)).strip()
            if line.lower() == "q":
                return confirmed
            if line.lower() == "s":
                break
            if line == "":
                confirmed[entry["item_id"]] = pre if pre != "unclassified" else "X"
                break
            code = normalise(line)
            if code is None:
                print("not a class: use F1 F2 F2c F3 F4 F5 F6 F7, D, X, Enter, s or q")
                continue
            confirmed[entry["item_id"]] = code
            break
    return confirmed


def summarise(confirmed: dict[str, str], pre: dict[str, str | None]) -> dict:
    from rca.harness.taxonomy import ROLLUP

    counts = Counter(confirmed.values())
    rollup = {name: sum(counts.get(label, 0) for label in members) for name, members in ROLLUP}
    rollup["no incident detected (not a system error)"] = counts.get("D", 0)
    rollup["none of these"] = counts.get("X", 0)
    changed = sorted(item for item, label in confirmed.items() if (pre.get(item) or "X") != label)
    return {"n_confirmed": len(confirmed), "class_counts": dict(sorted(counts.items())), "rollup": rollup,
            "items_changed_by_the_person": changed, "classes_by_item": dict(sorted(confirmed.items()))}


def build_entries(run: Path, eval_dir: Path) -> list[dict]:
    from rca.harness.gold import load_truth
    from rca.harness.schema import read_jsonl
    from rca.harness.taxonomy import classify_failure

    truth = load_truth(eval_dir)
    outputs = {row["item_id"]: row for row in read_jsonl(run / "items.jsonl")}
    rescored = run / "rescored" / "scored.jsonl"
    scored = read_jsonl(rescored if rescored.is_file() else run / "scored.jsonl")
    entries = []
    for row in scored:
        if row.get("passed"):
            continue
        output = outputs.get(row["item_id"], {})
        verdict = classify_failure(output, truth[row["item_id"]], row)
        entries.append({
            "item_id": row["item_id"], "family": row.get("family"), "expected": row.get("expected_outcome"),
            "causes": list(truth[row["item_id"]].causes), "outcome": output.get("outcome"),
            "ranked": [(r["cause"], r.get("confidence")) for r in output.get("ranked", [])],
            "confidence": output.get("confidence"), "error": output.get("error"), "detected": row.get("detected"),
            "prelabel": verdict["primary"], "labels": verdict["labels"],
        })
    return entries


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", type=Path, default=ROOT / "data" / "eval" / "runs" / "heldout" / "agent" / "heldout-run-2")
    parser.add_argument("--system", default="agent")
    parser.add_argument("--eval-dir", type=Path, default=ROOT / "eval")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    entries = build_entries(args.run, args.eval_dir)
    saved = json.loads(args.out.read_text(encoding="utf-8")) if args.out.is_file() else {}
    done = dict(saved.get("classes_by_item", {}))

    def ask(entry: dict, number: int, total: int) -> str:
        print("\n" + "=" * 100)
        print(f"failed item {number} of {total}: {entry['item_id']}  family {entry['family']}  detected {entry['detected']}")
        print(f"expected: {entry['expected']}  true causes: {entry['causes'] or 'none'}")
        print(f"answered: {entry['outcome']}  ranked {entry['ranked'] or 'none'}  confidence {entry['confidence']}")
        print(f"error: {entry['error']}")
        print(f"code pre-label: {entry['prelabel'] or 'unclassified'}  (all labels: {entry['labels'] or 'none'})")
        return input("Enter accepts; or F1 F2 F2c F3 F4 F5 F6 F7, D (not detected), X (none), s skip, q quit > ")

    try:
        confirmed = review_items(entries, done, ask)
    except (KeyboardInterrupt, EOFError):
        confirmed = done
    pre = {entry["item_id"]: entry["prelabel"] for entry in entries}
    label = "synthetic held-out failures of one run; classes confirmed by a person"
    result = {"data_label": label, "system": args.system, "run": args.run.name, "n_failures": len(entries),
              **summarise(confirmed, pre)}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"\nsaved {args.out}: {result['n_confirmed']} of {len(entries)} confirmed; roll-up {result['rollup']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
