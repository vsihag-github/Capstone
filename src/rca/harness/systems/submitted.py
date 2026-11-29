"""This line's investigator through the harness (system id `submitted`), added 28 Nov 2026. It changes none of its logic.

It runs, on the harness world, exactly what `agent/queue.collect_pending` runs live: `runner.collect` (the checklist, labels and
the re-test) and, when the re-test confirms the drop, `runner.rank_collected` (the Qwen3-8B ranking through the gateway,
validation, historical hints, the inconclusive report). The answer is then mapped to the harness outcome:

* re-test `recovered` -> `no_confirmed_drop`; `waiting` or `not_yet_confirmable` -> `not_yet_confirmable`; `unavailable` ->
  `inconclusive`; a ranking that failed validation, an abstention or a hand-off to review -> `inconclusive`;
* a validated ranking -> its candidates, in order, with their confidence. The mapping (pre-registered in
  `docs/review/EVAL_PLAN_THEIRS.md`) is `RCA_SUBMITTED_MAPPING`: `hypothesis` (default) scores them as a `cause_list`; `strict`
  keeps the report's own outcome, `inconclusive`, since this line never claims a confirmed cause.

The system sees only the four request keys of `rca.harness.worlds`; never the family, the fault, the seed or the truth.
"""

import json
import os
import sqlite3
import tempfile
from collections.abc import Callable
from pathlib import Path

from rca.agent.queue import CORPUS
from rca.agent.runner import collect, rank_collected
from rca.agent.store import InvestigationStore
from rca.core.config import get_settings
from rca.llm.gateway import CallLog, Gateway
from rca.obs import get_tracer

SYSTEM = "submitted"
MAPPING_ENV = "RCA_SUBMITTED_MAPPING"
RETEST_OUTCOMES = {
    "recovered": "no_confirmed_drop",
    "waiting": "not_yet_confirmable",
    "not_yet_confirmable": "not_yet_confirmable",
    "unavailable": "inconclusive",
}


def make_gateway(path: Path) -> Gateway:
    return Gateway(get_settings(), log=CallLog(path))


def _tokens(path: Path, investigation_id: str) -> tuple[int, int]:
    with sqlite3.connect(path) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='llm_calls'").fetchone():
            return 0, 0
        row = db.execute(
            "SELECT coalesce(sum(prompt_tokens),0), coalesce(sum(completion_tokens),0) FROM llm_calls WHERE investigation_id=?",
            (investigation_id,),
        ).fetchone()
    return int(row[0]), int(row[1])


def to_output(store: InvestigationStore, investigation_id: str, mapping: str) -> dict:
    row = store.get(investigation_id)
    events = store.events_after(0, investigation_id)
    kinds = [event["type"] for event in events]
    retest = next((json.loads(e["payload"]) for e in reversed(events) if e["type"] == "retest_result"), None)
    prompt_tokens, completion_tokens = _tokens(store.path, investigation_id) if row["model_calls"] else (0, 0)
    review = next((json.loads(e["payload"]) for e in reversed(events) if e["type"] == "review_requested"), None)
    proposals = [json.loads(e["payload"]) for e in events if e["type"] == "ranking_proposed"]
    diagnosis = {  # why a ranking was not accepted (diagnostic only; no effect on the outcome)
        "review_reason": review and review.get("reason"),
        "validation_errors": [p.get("validation_errors") for p in proposals],
        "proposed_causes": [[c["cause"] for c in p["proposal"]["candidates"]] for p in proposals],
        "model_errors": [json.loads(e["payload"]).get("error") for e in events
                         if e["type"] == "model_call_finished" and json.loads(e["payload"]).get("error")],
    }
    payloads = {kind: [json.loads(e["payload"]) for e in events if e["type"] == kind]
                for kind in ("tool_called", "evidence_labelled", "historical_hints_result")}
    hints = payloads["historical_hints_result"][-1] if payloads["historical_hints_result"] else {}
    model_failed = bool(diagnosis["model_errors"] or (diagnosis["review_reason"] and "ranking" in diagnosis["review_reason"]))
    taxonomy = {  # what harness/taxonomy.py reads; built from the investigation's own events, never from the truth
        "tools_called": [p["tool"] for p in payloads["tool_called"]],
        "labeler": [{"evidence_id": eid, "label": p["label"]}
                    for p in payloads["evidence_labelled"] for eid in p["evidence_ids"]],
        "retrieved": [d["id"] for d in hints.get("documents", [])], "cited_documents": [],
        "invalid_output": bool(diagnosis["validation_errors"]) and model_failed,
        "model_failure": model_failed,  # endpoint down, budget out, or the ranking failed validation: not a chosen abstention
    }
    common = {
        "steps": row["model_calls"], "tool_calls": row["tool_calls"], "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens, "cap_hit": "model call budget exhausted" in str(events[-1]["payload"]),
        "trace": {"state": row["state"], "retest": retest and retest["status"], "events": kinds, "mapping": mapping,
                  **diagnosis, **taxonomy},
    }
    report = json.loads(row["report"]) if row["report"] else None
    if report is None:
        status = retest["status"] if retest else "unavailable"
        outcome = RETEST_OUTCOMES.get(status, "inconclusive")
        return {"outcome": outcome, "ranked": [], "confidence": None, "completed": row["state"] != "running", **common}
    ranked = [{"cause": item["cause"], "confidence": item["confidence"].capitalize()} for item in report["ranked_hypotheses"]]
    if mapping == "strict" or not ranked:
        return {"outcome": "inconclusive", "ranked": [], "confidence": None, "completed": True, **common}
    return {"outcome": "cause_list", "ranked": ranked, "confidence": ranked[0]["confidence"], "completed": True, **common}


async def run_with(
    request: dict, *, make: Callable[[Path], Gateway] = make_gateway, mapping: str | None = None
) -> dict:
    context = request.get("context")
    if context is None:  # the detector raised no incident: live, no investigation would have been queued
        return {"outcome": "inconclusive", "completed": False, "error": "the detector raised no incident for this world"}
    mapping = mapping or os.environ.get(MAPPING_ENV, "").strip() or "hypothesis"
    if mapping not in ("hypothesis", "strict"):
        raise ValueError(f"{MAPPING_ENV} must be hypothesis or strict")
    if request.get("split") == "heldout" and mapping != "hypothesis":
        raise ValueError("the held-out mapping is pre-registered as hypothesis; strict is a secondary offline rescoring")
    investigation_id = f"{SYSTEM}:{request.get('split', 'dev')}:{request['item_id']}"
    tools = request["world"].tool_context(context)
    with tempfile.TemporaryDirectory(prefix="rca-submitted-") as folder:
        store = InvestigationStore(Path(folder) / "investigator.db")
        model = make(store.path)  # the call log lives beside the investigation, as live
        try:
            with get_tracer().investigation(investigation_id, end=True, system=SYSTEM):
                store.start(investigation_id, request["item_id"])
                collect(investigation_id, request["item_id"], tools, store, CORPUS, defer_ranking=True)
                if store.get(investigation_id)["state"] == "running":
                    await rank_collected(investigation_id, tools.spec, store, model, context=tools)
            return to_output(store, investigation_id, mapping)
        finally:
            tools.telemetry.close()


def run_item(request: dict):
    return run_with(request)


run_item.needs_world = True  # type: ignore[attr-defined]
run_item.needs_corpus = True  # type: ignore[attr-defined]  # historical hints are part of the system; no index, no run
