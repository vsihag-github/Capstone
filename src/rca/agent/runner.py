"""Conservative checklist executor; evidence collection is not a diagnostic verdict."""

from dataclasses import dataclass
from pathlib import Path

from rca.agent.checklist import plan
from rca.agent.store import InvestigationStore
from rca.tools import ToolContext, call_tool

MAX_TOOLS = 20


@dataclass(frozen=True)
class Collection:
    investigation_id: str
    evidence_ids: tuple[str, ...]
    incomplete: bool = True  # re-test, labels and verdict are not implemented yet
    reason: str = "diagnostic re-test and evidence labelling not implemented"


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
    if row["state"] not in ("queued", "interrupted"):
        raise ValueError("investigation cannot be collected again")
    checks = plan(ctx, corpus, without_rag=without_rag)
    if len(checks) > MAX_TOOLS:
        raise ValueError("checklist exceeds tool budget")
    if not store.claim(investigation_id):
        raise ValueError("investigation already claimed")
    prior = store.evidence_for(investigation_id)
    if len(prior) > len(checks):
        raise ValueError("stored evidence exceeds the checklist")
    ids = [item["id"] for item in prior]
    store.event(investigation_id, "step_started", {"step": "checks", "resuming_after": len(prior)})
    for check in checks[len(prior) :]:
        store.event(investigation_id, "tool_called", {"tool": check.tool, "signals": check.signals})
        evidence = call_tool(check.tool, check.args, ctx)
        ids.append(store.add_evidence(investigation_id, evidence))
    store.checkpoint(investigation_id, "checks", ids, tool_calls=len(ids))
    store.finish_incomplete(investigation_id, "no verdict: re-test and labels not implemented")
    return Collection(investigation_id, tuple(ids))
