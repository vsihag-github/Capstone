"""Conservative checklist executor; evidence collection is not a diagnostic verdict."""

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path

from rca.agent.checklist import plan
from rca.agent.labels import label_signal
from rca.agent.model_ranker import propose_ranking
from rca.agent.ranking import SignalFinding
from rca.agent.retest import run as retest
from rca.agent.store import InvestigationStore
from rca.core.spec import Spec
from rca.llm.gateway import Gateway
from rca.tools import Evidence, ToolContext, call_tool

MAX_TOOLS = 20


def retest_deadline(trigger_at: datetime | None, queued_at: str) -> datetime:
    """A detector episode's re-test window starts at the alarm, not the earlier injection queue."""
    return (trigger_at or datetime.fromisoformat(queued_at)).replace(tzinfo=None) + timedelta(minutes=10)


@dataclass(frozen=True)
class Collection:
    investigation_id: str
    evidence_ids: tuple[str, ...]
    incomplete: bool = True  # ranking, report and human actions are not implemented yet
    reason: str = "diagnostic ranking and report not implemented"


def collect(
    investigation_id: str,
    incident_id: str,
    ctx: ToolContext,
    store: InvestigationStore,
    corpus: Path,
    *,
    without_rag: bool = False,
    defer_ranking: bool = False,
) -> Collection:
    """Execute the deterministic subset once, persist each result, and never claim a cause."""
    if store.get(investigation_id) is None and not store.start(investigation_id, incident_id):
        raise ValueError("incident already has an active investigation")
    row = store.get(investigation_id)
    if row["incident_id"] != incident_id:
        raise ValueError("investigation belongs to another incident")
    if row["state"] not in ("queued", "interrupted", "awaiting_retest"):
        raise ValueError("investigation cannot be collected again")
    checks = plan(ctx, corpus, without_rag=without_rag)
    if len(checks) > MAX_TOOLS:
        raise ValueError("checklist exceeds tool budget")
    if not store.claim(investigation_id):
        raise ValueError("investigation already claimed")
    prior = store.evidence_for(investigation_id)
    if len(prior) > len(checks):
        raise ValueError("stored evidence exceeds the checklist")
    # Do not label evidence from a previous snapshot or a changed plan after a crash.
    # A complete checklist awaiting the re-test is allowed to use later final buckets.
    checks_done = "checks" in json.loads(store.get(investigation_id)["checkpoint"]).get("steps", [])
    for check, item in zip(checks, prior, strict=False):
        saved = Evidence.model_validate_json(item["record"])
        if not checks_done and (
            saved.tool != check.tool or saved.args != check.args or saved.as_of != ctx.as_of.isoformat()
        ):
            reason = "saved checklist snapshot or plan changed; evidence cannot be safely resumed"
            store.finish_incomplete(investigation_id, reason)
            return Collection(investigation_id, tuple(row["id"] for row in prior), reason=reason)
    ids = [item["id"] for item in prior]
    if len(prior) < len(checks):
        store.event(investigation_id, "step_started", {"step": "checks", "resuming_after": len(prior)})
        for check in checks[len(prior) :]:
            store.event(investigation_id, "tool_called", {"tool": check.tool, "signals": check.signals})
            evidence = call_tool(check.tool, check.args, ctx)
            ids.append(store.add_evidence(investigation_id, evidence))
        store.checkpoint(investigation_id, "checks", ids, tool_calls=len(ids))
    if "labels" not in json.loads(store.get(investigation_id)["checkpoint"]).get("steps", []):
        findings = {}
        for check, evidence_row in zip(checks, store.evidence_for(investigation_id), strict=True):
            record = Evidence.model_validate_json(evidence_row["record"])
            for signal_id in check.signals:
                findings[signal_id] = label_signal(
                    signal_id, evidence_row["id"], record, ctx.spec,
                    onset=ctx.incident.onset, as_of=datetime.fromisoformat(record.as_of),
                )
        for _, signal in ctx.spec.causes.all_signals():
            findings.setdefault(
                signal.id, label_signal(signal.id, None, None, ctx.spec, onset=ctx.incident.onset, as_of=ctx.as_of)
            )
        store.save_findings(investigation_id, findings)
    result = retest(ctx)
    store.event(investigation_id, "retest_result", asdict(result))
    # A queued injection may wait for its first final alarm; queue time is not a re-test deadline.
    # The primary monitor's alert time (set by the detector) begins the wait for fresh post-trigger data.
    deadline = retest_deadline(ctx.incident.started, row["started_at"])
    if result.status == "waiting" and ctx.as_of < deadline:
        store.await_retest(investigation_id)
        reason = result.reason
    elif result.status == "confirmed" and defer_ranking:
        reason = "fresh-data re-test confirmed; awaiting validated model ranking"
        store.event(investigation_id, "ranking_ready", {"retest": result.status})
    else:
        reason = f"re-test {result.status}: {result.reason}; ranking and report not implemented"
        if result.status == "waiting":
            reason = (
                "re-test unavailable: no final post-trigger data before the investigation deadline; "
                "ranking and report not implemented"
            )
        store.finish_incomplete(investigation_id, reason)
    return Collection(investigation_id, tuple(ids), reason=reason)


async def rank_collected(
    investigation_id: str, spec: Spec, store: InvestigationStore, gateway: Gateway, *, retry_pre_network: bool = False
) -> None:
    """Rank only confirmed, persisted evidence; never turn a ranking into an unreviewed report."""
    row = store.get(investigation_id)
    if row is None or row["state"] != "running":
        raise ValueError("ranking requires a running investigation")
    events = store.events_after(0, investigation_id)
    latest_retest = next((json.loads(event["payload"]) for event in reversed(events)
                          if event["type"] == "retest_result"), None)
    if latest_retest is None or latest_retest["status"] != "confirmed":
        raise ValueError("ranking requires a persisted confirmed re-test")
    if any(event["type"] == "ranking_validated" for event in events):
        store.finish_incomplete(investigation_id, "validated ranking retained; report not implemented")
        return
    if retry_pre_network:
        if not any(event["type"] == "model_retry_started" for event in events):
            raise ValueError("retry must be claimed from saved reviewer handoff")
        failures = [json.loads(event["payload"]).get("error") for event in events
                    if event["type"] == "model_call_finished"]
        if failures != ["language model not configured"] or any(e["type"] == "ranking_proposed" for e in events):
            raise ValueError("only a pre-network configuration failure is retryable")
    elif any(event["type"] in ("model_call_started", "ranking_proposed") for event in events):
        store.request_human_review(investigation_id, "ranking attempt interrupted; review before retrying")
        return
    findings = {payload["signal"]: SignalFinding.model_validate(payload)
                for event in events if event["type"] == "evidence_labelled"
                for payload in (json.loads(event["payload"]),)}
    records = {item["id"]: Evidence.model_validate_json(item["record"])
               for item in store.evidence_for(investigation_id)}
    try:
        result = await propose_ranking(investigation_id, findings, set(records), "confirmed", spec, gateway, store,
                                       evidence=records)
    except ValueError:
        # An oversized or inconsistent persisted packet cannot be repaired by retrying on every queue poll.
        store.request_human_review(investigation_id, "ranking packet could not be validated")
        return
    if result.accepted:
        store.finish_incomplete(investigation_id, "model ranking validated; report not implemented")
