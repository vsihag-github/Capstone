"""The live, rule-based collector (rule-based baseline, 0 model calls): checklist, re-test, verdict, validated report.

It runs the rule-based checks (`rule_baseline.checks`), stores each result, and re-tests the drop on fresh final data. While the
re-test is still `waiting` it hands the investigation back (`awaiting_retest`); once it has settled, or the ten-minute deadline
has passed, it runs the same verdict step as `rule_baseline.run` (`.judge`) over the evidence, writes the checked report
(`rca.agent.live_report`) and completes the investigation. An abstention is stored as that outcome label, never as a cause.
The language-model agent replaces this reporter later (docs/deviations.md, 2026-11-23).
"""

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path

from rca.agent import live_report, rule_baseline
from rca.agent.retest import run as retest
from rca.agent.store import InvestigationStore
from rca.tools import Evidence, ToolContext, call_tool

MAX_TOOLS = rule_baseline.MAX_TOOLS


@dataclass(frozen=True)
class Collection:
    investigation_id: str
    evidence_ids: tuple[str, ...]
    incomplete: bool = True  # True while the re-test is awaited; False once a checked report is stored
    reason: str = ""
    outcome: str | None = None


def collect(
    investigation_id: str,
    incident_id: str,
    ctx: ToolContext,
    store: InvestigationStore,
    corpus: Path,
    *,
    without_rag: bool = False,
) -> Collection:
    """Run the rule-based checks once, persist each result, then finish with a checked report when the re-test allows."""
    if store.get(investigation_id) is None and not store.start(investigation_id, incident_id):
        raise ValueError("incident already has an active investigation")
    row = store.get(investigation_id)
    if row["incident_id"] != incident_id:
        raise ValueError("investigation belongs to another incident")
    if row["state"] not in ("queued", "interrupted", "awaiting_retest"):
        raise ValueError("investigation cannot be collected again")
    # always the rule-based list: no retrieval, no model (`without_rag` is kept for callers)
    checks = rule_baseline.checks(ctx, corpus)
    if len(checks) > MAX_TOOLS:
        raise ValueError("checklist exceeds tool budget")
    if not store.claim(investigation_id):
        raise ValueError("investigation already claimed")
    prior = store.evidence_for(investigation_id)
    if len(prior) > len(checks):
        raise ValueError("stored evidence exceeds the checklist")
    ids = [item["id"] for item in prior]
    if len(prior) < len(checks):
        store.event(investigation_id, "step_started", {"step": "checks", "resuming_after": len(prior)})
        for check in checks[len(prior) :]:
            store.event(investigation_id, "tool_called", {"tool": check.tool, "signals": check.signals})
            evidence = call_tool(check.tool, check.args, ctx)
            ids.append(store.add_evidence(investigation_id, evidence))
        store.checkpoint(investigation_id, "checks", ids, tool_calls=len(ids))
    result = retest(ctx)
    store.event(investigation_id, "retest_result", asdict(result))
    deadline = datetime.fromisoformat(row["started_at"]).replace(tzinfo=None) + timedelta(minutes=10)
    if result.status == "waiting" and ctx.as_of < deadline:
        store.await_retest(investigation_id)
        return Collection(investigation_id, tuple(ids), reason=result.reason)
    records = {item["id"]: Evidence.model_validate_json(item["record"]) for item in store.evidence_for(investigation_id)}
    judged = rule_baseline.judge(ctx, tuple(records[i] for i in ids), result)
    screen, defects = live_report.screen_report(investigation_id, incident_id, judged, ids, records, ctx.spec)
    if defects:
        store.event(investigation_id, "report_defects", {"defects": defects})
    store.finish(investigation_id, judged.outcome, screen.model_dump_json())
    reason = f"re-test {result.status}: {result.reason}; rule-based report written (outcome: {judged.outcome})"
    return Collection(investigation_id, tuple(ids), incomplete=screen.incomplete, reason=reason, outcome=judged.outcome)
