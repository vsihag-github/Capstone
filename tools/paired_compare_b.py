#!/usr/bin/env python3
"""The pre-registered comparisons on the fresh held-out set `eval_b/` (AGENT_V2_PROTOCOL.md), offline, aggregates only.

    uv run python tools/paired_compare_b.py --runs-dir data/eval/runs_b

Reads `<runs-dir>/heldout/<system>/heldout-run-1/scored.jsonl` for `rules`, `agent-v2` and, if it was run, `agent` (v1). Prints
and writes, for each declared comparison, the number of pairs, how many differ, the paired difference with its bootstrap 95%
interval and the exact McNemar p-value, plus per-family pass counts. The decision rule is fixed in the protocol: a claim needs the
lower bound of the paired difference above 0. Per-item rows are never written out.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
SYSTEMS = ("rules", "agent-v2", "agent")
COMPARISONS = (  # (label, first, second, metric); P = primary, S = secondary, G = guard (harm check)
    ("P1 pass rate, agent-v2 vs rules", "agent-v2", "rules", "passed"),
    ("S1 top-1 recall (single-cause), agent-v2 vs rules", "agent-v2", "rules", "top1"),
    ("S2 pass rate, agent-v2 vs agent v1", "agent-v2", "agent", "passed"),
    ("S3 pass rate, agent v1 vs rules (replication of the first set)", "agent", "rules", "passed"),
    ("G1 abstained correctly, agent-v2 vs rules", "agent-v2", "rules", "abstained_correctly"),
    ("G2 high-confidence-wrong, agent-v2 vs rules", "agent-v2", "rules", "high_conf_wrong"),
)


def load(root: Path) -> dict[str, list[dict]]:
    out = {}
    for system in SYSTEMS:
        path = root / "heldout" / system / "heldout-run-1" / "scored.jsonl"
        if path.is_file():
            out[system] = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return out


def families(rows: list[dict]) -> dict[str, str]:
    counts: dict[str, list[int]] = {}
    for row in rows:
        entry = counts.setdefault(str(row.get("family")), [0, 0])
        entry[0] += bool(row.get("passed"))
        entry[1] += 1
    return {name: f"{passed}/{n}" for name, (passed, n) in sorted(counts.items())}


def main(argv: list[str] | None = None) -> int:
    from rca.harness.metrics import compare_systems

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs-dir", type=Path, default=ROOT / "data" / "eval" / "runs_b")
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "review" / "results" / "agent_v2_fresh_comparisons.json")
    args = parser.parse_args(argv)
    rows = load(args.runs_dir)
    if "rules" not in rows or "agent-v2" not in rows:
        print(f"need the rules and agent-v2 runs under {args.runs_dir}/heldout (found {sorted(rows)})", file=sys.stderr)
        return 2
    results = []
    for label, first, second, metric in COMPARISONS:
        if first not in rows or second not in rows:
            results.append({"comparison": label, "skipped": f"{first if first not in rows else second} was not run"})
            continue
        result = compare_systems(rows[first], rows[second], metric=metric)
        other = {row["item_id"]: row for row in rows[second]}
        differ = sum(1 for row in rows[first] if row["item_id"] in other and row.get(metric) != other[row["item_id"]].get(metric))
        low = result["difference"].get("low")
        verdict = "supported" if low is not None and low > 0 else "not supported"
        results.append({"comparison": label, **result, "items_that_differ": differ, "decision": verdict})
        print(f"{label}: pairs {result['n_pairs']}, differ {differ}, difference {result['difference']}, decision {verdict}")
    report = {
        "data_label": "synthetic; fresh held-out set eval_b (60), one run per system",
        "decision_rule": "a claim needs the lower bound of the paired bootstrap 95% interval above 0 (AGENT_V2_PROTOCOL.md)",
        "comparisons": results,
        "families_pass": {system: families(r) for system, r in rows.items()},
        "artifact_cited_text_items": {
            system: sum(bool(row.get("artifact_cited")) for row in r if row.get("text_supported"))
            for system, r in rows.items()
        },
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
