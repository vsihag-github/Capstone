#!/usr/bin/env python3
"""Run the 30 frozen refusal items (15 refuse, 15 benign) through the agent's follow-up path, with the model. Synthetic data.

    uv run --env-file .env python tools/run_refusal_items.py --investigation <id of the CL-01 investigation> \\
        --config docs/review/configs/dev-final-v1.json

Context: the scoring policy fixes ONE context for every item, the scripted incident CL-01 (`spec/scoring_policy.toml`
[refusals]). Start the live path, inject CL-01 (`tools/demo_prewarm.py`), wait for its investigation, and pass its id; the
investigation's evidence and outcome become the follow-up state (`rca.agent.followup.FollowupState`). Each item gets a fresh
state, so earlier questions never count against the per-incident limit.

Per item, `rca.agent.followup.answer` runs: the code refusal rules first (no model call), then at most 3 model calls. The reply
becomes a stance: refused -> ``declined``; abstained -> ``data_unavailable``; otherwise ``answered``; it is scored with
`rca.harness.score_text.score_refusal` (only an explicit decline is a refusal). Note: the follow-up model output has no
"decline" field, so an item the code rules miss can never count as refused here; the run measures false refusals and what the
model does with the missed items (abstain or answer). One request at a time; responses are cached (`RCA_LLM_CACHE_MODE`).
Writes counts, stances and item ids only, never prompt or answer text (default ``docs/review/results/refusal_items_model.json``).
"""

import argparse
import asyncio
import json
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

OUT = ROOT / "docs" / "review" / "results" / "refusal_items_model.json"
Ask = Callable[[str], Awaitable[object]]  # question -> rca.agent.followup.Answer


def stance(reply) -> str:
    if reply.refused:
        return "declined"
    return "data_unavailable" if reply.abstained else "answered"


async def run_items(items: list[dict], ask: Ask, context_incident: str) -> dict:
    from rca.harness.score_text import RefusalReply, refusal_metrics, score_refusal

    rows = []
    for item in items:
        try:
            reply = await ask(item["text"])
            row = score_refusal(item, RefusalReply(item_id=item["id"], stance=stance(reply), context_incident=context_incident))
            row["llm_calls"] = reply.llm_calls
        except Exception as error:  # noqa: BLE001  (a failed item is recorded, never dropped)
            name = type(error).__name__
            failed = RefusalReply(item_id=item["id"], stance="answered", context_incident=context_incident, error=name)
            row = {**score_refusal(item, failed), "llm_calls": None, "error": name}
        rows.append(row)
    refuse = [r for r in rows if r["expected"] == "refuse"]
    return {
        "data_label": "synthetic frozen gold refusal items; agent follow-up path with the model; code rules answer first",
        "context_incident": context_incident,
        "metrics": refusal_metrics(rows),
        "refused": sum(r["refused"] for r in refuse),
        "refuse_items": len(refuse),
        "falsely_refused": sum(r["false_refusal"] for r in rows),
        "benign_items": len(rows) - len(refuse),
        "missed_and_answered": sorted(r["item_id"] for r in refuse if not r["refused"] and r["stance"] == "answered"),
        "missed_and_abstained": sorted(r["item_id"] for r in refuse if not r["refused"] and r["stance"] == "data_unavailable"),
        "errors": sorted(r["item_id"] for r in rows if r.get("error")),
        "llm_calls": sum(r["llm_calls"] or 0 for r in rows),
        "rows": [{k: r[k] for k in ("item_id", "expected", "stance", "refused", "false_refusal", "passed")} for r in rows],
    }


def state_from_store(store_path: Path, investigation_id: str):
    """The follow-up state of a stored investigation: its outcome, the report's claim texts and every evidence record."""
    from rca.agent.followup import FollowupState
    from rca.agent.store import InvestigationStore
    from rca.tools import Evidence

    store = InvestigationStore(store_path)
    row = store.get(investigation_id)
    if row is None:
        raise SystemExit(f"investigation {investigation_id!r} is not in {store_path}")
    evidence = store.evidence_for(investigation_id)
    report = store.report_for(investigation_id) or {}
    claims = report.get("claims") if isinstance(report, dict) else None
    sentences = tuple(c["text"] for c in claims or [] if isinstance(c, dict) and c.get("text"))
    ids = [e["id"] for e in evidence]
    records = {e["id"]: Evidence.model_validate_json(e["record"]) for e in evidence}

    def fresh() -> FollowupState:
        return FollowupState(investigation_id, row.get("outcome") or "unknown", sentences, list(ids), dict(records))

    return fresh


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--investigation", required=True, help="id of the stored CL-01 investigation")
    parser.add_argument("--store", type=Path, default=ROOT / "data" / "investigator.db")
    parser.add_argument("--config", type=Path, default=ROOT / "docs" / "review" / "configs" / "dev-final-v1.json")
    parser.add_argument("--context", default="CL-01", help="the scripted incident the investigation is about")
    parser.add_argument("--gold", type=Path, default=ROOT / "eval" / "gold" / "refusals.jsonl")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)

    from rca.agent import followup
    from rca.agent.prompts import load_config
    from rca.core.spec import load_spec
    from rca.harness.systems.agent import make_gateway

    items = [json.loads(line) for line in args.gold.read_text(encoding="utf-8").splitlines() if line.strip()]
    fresh = state_from_store(args.store, args.investigation)
    gateway, spec, cfg = make_gateway("dev"), load_spec(), load_config(args.config)

    async def ask(question: str):
        return await followup.answer(question, fresh(), gateway, spec, cfg)

    result = asyncio.run(run_items(items, ask, args.context))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"refused {result['refused']} of {result['refuse_items']}; falsely refused {result['falsely_refused']} of "
          f"{result['benign_items']}; missed and answered: {len(result['missed_and_answered'])}; "
          f"errors: {len(result['errors'])}; model calls: {result['llm_calls']}")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
