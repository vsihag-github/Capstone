#!/usr/bin/env python3
"""Measure the agent's text channel on the 20 DEV incidents with no model call (AGENT_DIAGNOSIS.md, step 1.3).

    uv run python tools/agent_v2_dev_probe.py --base data/base_b --out docs/review/results/agent_v2_dev_probe.json

For each dev world: the rule-based verdict (the agent's verdict engine on the checklist evidence), the rank of each true cause,
which causes pass the labeler's stage gate, and for each true cause whether the v1 and the v2 code-written text query return
snippets, and whether the decisive artifact (text-supported items) is among them. Dev only: the held-out split is refused, and
nothing under eval/truth is read (the true causes of a dev item are in its public gold spec). Synthetic data."""

import argparse
import json
import sys
from pathlib import Path

from rca.agent import nodes, rule_baseline
from rca.agent.plan_menu import text_item
from rca.agent.prompts import TEXT_QUERIES, AgentConfig
from rca.agent.text_v2 import QUERIES_V2
from rca.harness.generate import GoldSpec
from rca.harness.gold import load_items
from rca.harness.worlds import WorldProvider
from rca.tools import call_tool

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "corpus"


def search(ctx, cause: str, query: str) -> list[str]:
    item = text_item(ctx, cause, query)
    found = call_tool(item.tool, item.args, ctx)
    return [str(s.get("id")) for s in (found.data.get("snippets") or [])] if found.status.value == "ok" else []


def probe(item, provider: WorldProvider) -> dict:
    gold = GoldSpec.model_validate(item.model_extra["gold"])
    causes = sorted({f.cause for f in gold.incident.faults if f.cause})
    with provider.open(item) as opened:
        context = opened.request.get("context")
        if context is None:
            return {"id": item.item_id, "family": gold.family, "detected": False}
        ctx = opened.request["world"].tool_context(context)
        try:
            result = rule_baseline.run(ctx, CORPUS)
            verdict, cfg = result.verdict, AgentConfig()
            ranked = verdict.ranked
            gated = [c for c in ranked if nodes.gate(ctx.spec, cfg, c, result.evidence, verdict)[0]]
            decisive = set(opened.sealed.get("decisive_artifacts") or [])
            rows = {}
            for cause in causes:
                v1, v2 = search(ctx, cause, TEXT_QUERIES[cause]), search(ctx, cause, QUERIES_V2[cause])
                rows[cause] = {
                    "rank": ranked.index(cause) + 1,
                    "level": next(c.level for c in verdict.causes if c.cause == cause),
                    "gated": cause in gated,
                    "gated_position": gated.index(cause) + 1 if cause in gated else None,
                    "v1_snippets": len(v1),
                    "v2_snippets": len(v2),
                    "v1_decisive_found": bool(decisive & set(v1[:3])),  # v1 shows the labeler 3 snippets
                    "v2_decisive_found": bool(decisive & set(v2[:6])),
                }
        finally:
            ctx.telemetry.close()
    return {
        "id": item.item_id,
        "family": gold.family,
        "detected": True,
        "outcome": verdict.outcome,
        "top1": ranked[0],
        "gated": gated,
        "first_gated": gated[0] if gated else None,
        "decisive_artifacts": len(decisive),
        "true_causes": rows,
    }


def summary(rows: list[dict]) -> dict:
    det = [r for r in rows if r.get("detected")]
    cells = [(r, c, v) for r in det for c, v in r["true_causes"].items()]
    text = [(r, c, v) for r, c, v in cells if r["family"] == "text_decisive"]
    return {
        "items": len(rows),
        "detected": len(det),
        "true_cause_rows": len(cells),
        "v1_query_no_snippet": sum(v["v1_snippets"] == 0 for _, _, v in cells),
        "v2_query_no_snippet": sum(v["v2_snippets"] == 0 for _, _, v in cells),
        "text_items": len(text),
        "text_v1_decisive_found": sum(v["v1_decisive_found"] for _, _, v in text),
        "text_v2_decisive_found": sum(v["v2_decisive_found"] for _, _, v in text),
        "true_cause_gated": sum(v["gated"] for _, _, v in cells),
        "true_cause_is_first_gated": sum(v["gated_position"] == 1 for _, _, v in cells),
        "true_cause_gated_but_not_first": sum(bool(v["gated"]) and v["gated_position"] != 1 for _, _, v in cells),
        "true_cause_in_first_3_gated": sum(bool(v["gated_position"]) and v["gated_position"] <= 3 for _, _, v in cells),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--eval-dir", type=Path, default=ROOT / "eval")
    parser.add_argument("--split", default="dev")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.split != "dev":
        print("dev only: the held-out split is never probed", file=sys.stderr)
        return 2
    provider = WorldProvider(args.base)
    try:
        rows = []
        for item in load_items(args.eval_dir, "dev"):
            rows.append(probe(item, provider))
            print(f"probed {item.item_id}", file=sys.stderr)
    finally:
        provider.close()
    report = {"data": "synthetic; 20 dev incidents; no model call", "summary": summary(rows), "items": rows}
    text = json.dumps(report, indent=2, sort_keys=True)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
