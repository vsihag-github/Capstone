"""Conservative checklist executor; evidence collection is not a diagnostic verdict."""

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path

from rca.agent.checklist import plan
from rca.agent.labels import label_signal
from rca.agent.retest import run as retest
from rca.agent.store import InvestigationStore
from rca.tools import Evidence, ToolContext, call_tool

MAX_TOOLS = 20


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
    deadline = datetime.fromisoformat(row["started_at"]).replace(tzinfo=None) + timedelta(minutes=10)
    if result.status == "waiting" and ctx.as_of < deadline:
        store.await_retest(investigation_id)
        reason = result.reason
    else:
        reason = f"re-test {result.status}: {result.reason}; ranking and report not implemented"
        if result.status == "waiting":
            reason = (
                "re-test unavailable: no final post-trigger data before the investigation deadline; "
                "ranking and report not implemented"
            )
        store.finish_incomplete(investigation_id, reason)
    return Collection(investigation_id, tuple(ids), reason=reason)
