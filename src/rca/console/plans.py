"""Live remediation routes for the Approval page: plan, approve, execute, undo (all under /api/investigations/{id}).

The plan comes from the stored, validated report (`rca.remediation.plan.propose`) and from the shop's *published* state only (the
change log in telemetry.db). It is recorded once in the audit log, so a reload, an execution and an undo all see the same plan and
hash. A plan exists only for a confirmed cause with a catalogue action whose target can be read from the published state; today
that is the ranking cause (the ranker rollback). Every other cause answers 404 on `/plan`, and the Approval page says so.

Follow-up questions need the language model, which this rule-based path does not use: the route says so, never invents.
"""

import os
import sqlite3
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from rca.agent.store import InvestigationStore
from rca.console.investigations import store_of
from rca.core.config import get_settings
from rca.core.spec import load_spec
from rca.remediation.api import Typed, plan_view
from rca.remediation.approval import Refused, Remediator, ShopTarget, load_plan
from rca.remediation.audit import AuditLog
from rca.remediation.plan import Proposal, propose
from rca.safety import refusal
from rca.telemetry.reader import open_read_only
from rca.ui.report import Report

router = APIRouter(prefix="/api/investigations/{investigation_id}")
RANKER = "ranking"


class Question(BaseModel):
    question: str


def latest_ranker_change(telemetry: Path) -> tuple[str, str | None, str | None] | None:
    """(change id, from version, to version) of the newest ranker change in the published change log, or None."""
    try:
        db = open_read_only(telemetry)
    except sqlite3.Error:
        return None
    try:
        row = db.execute(
            "SELECT id, from_value, to_value FROM change_log WHERE type='ranker_config' ORDER BY ts DESC, id DESC LIMIT 1"
        ).fetchone()
    except sqlite3.Error:
        return None
    finally:
        db.close()
    return tuple(row) if row else None  # type: ignore[return-value]


def live_fingerprint(telemetry: Path):
    """The published state a ranker plan was made against; compared again at approval and at execution."""

    def read() -> dict[str, str]:
        found = latest_ranker_change(telemetry)
        return {"ranker_version": (found[2] or "") if found else ""}

    return read


def build_plan(report: Report, telemetry: Path) -> Proposal | None:
    """Only the ranking cause has a target the published state can give: roll back to the version the last change replaced."""
    found = latest_ranker_change(telemetry)
    if found is None or not found[1] or found[1] == "mixed" or not found[2] or found[1] == found[2]:
        return None
    _, previous, current = found
    return propose(
        report.to_plan_dict(),
        load_spec(),
        fingerprint={"ranker_version": current},
        verified_active={RANKER: True},
        targets={
            RANKER: {
                "target": f"ranker {current} to {previous}",
                "params": {"to_version": previous, "expected_current": current},
            }
        },
    )


class Plans:
    """Everything the routes need, derived from the investigation store's folder (the same data folder in production)."""

    def __init__(self, store: InvestigationStore):
        self.store = store
        self.telemetry = store.path.parent / "telemetry.db"
        self.audit = AuditLog(store.path, store.clock)

    def remediator(self) -> Remediator:
        settings = get_settings()
        url = os.environ.get("RCA_WORLD_URL", "").strip() or f"http://127.0.0.1:{settings.world_port}"
        return Remediator(self.audit, ShopTarget(url), live_fingerprint(self.telemetry))

    def plan_for(self, investigation_id: str, remediator: Remediator) -> Proposal | None:
        raw = self.store.report_for(investigation_id)
        if raw is None:
            return None
        report = Report.model_validate(raw)
        recorded = load_plan(self.audit, plan_id_of(report))
        if recorded is not None:
            return recorded
        plan = build_plan(report, self.telemetry)
        if plan is not None:
            remediator.record_proposal(plan)
        return plan


def plan_id_of(report: Report) -> str:
    return f"{report.incident_id}:v1"


def _plans(request: Request) -> Plans:
    return Plans(store_of(request))


def _prepared(request: Request, investigation_id: str) -> tuple[Remediator, Proposal]:
    plans = _plans(request)
    try:
        remediator = plans.remediator()
    except Refused as refusal:
        raise HTTPException(409, {"error": str(refusal), "code": refusal.code}) from None
    plan = plans.plan_for(investigation_id, remediator)
    if plan is None:
        raise HTTPException(404, {"error": "this investigation has no remediation plan"})
    return remediator, plan


def _guarded(action):
    try:
        return action()
    except Refused as refusal:
        raise HTTPException(409, {"error": str(refusal), "code": refusal.code}) from None


@router.get("/plan")
def get_plan(request: Request, investigation_id: str):
    remediator, plan = _prepared(request, investigation_id)
    return plan_view(remediator, plan)


@router.post("/approve")
def approve(request: Request, investigation_id: str, body: Typed):
    remediator, plan = _prepared(request, investigation_id)
    _guarded(lambda: remediator.approve(plan, body.approver, body.typed))
    return plan_view(remediator, plan)


@router.post("/execute")
def execute(request: Request, investigation_id: str):
    remediator, plan = _prepared(request, investigation_id)
    _guarded(lambda: remediator.execute(plan))
    return plan_view(remediator, plan)


@router.post("/undo")
def undo(request: Request, investigation_id: str, body: Typed):
    remediator, plan = _prepared(request, investigation_id)
    _guarded(lambda: remediator.undo(plan, body.approver, body.typed))
    return plan_view(remediator, plan)


@router.post("/followup")
def followup(request: Request, investigation_id: str, body: Question) -> dict:
    """A refused question gets the fixed message here, on the server, and goes to no model (the Streamlit check is only a convenience).

    Otherwise follow-ups are answered by the language model, which the rule-based path does not use: say so, never fake an answer.
    """
    store = store_of(request)
    if store.get(investigation_id) is None:
        raise HTTPException(404, "Investigation not found")
    decision = refusal.classify(body.question)
    if decision.refuse:
        return {
            "answer": decision.message, "abstained": True, "refused": True, "category": decision.category.value,
            "citations": [], "model_calls": 0,
        }
    if get_settings().llm_configured:
        why = "Follow-up answers are not built into the rule-based investigation; the model agent is not part of it."
    else:
        why = "Follow-up questions need the language model, and it is not configured here (LLM_API_KEY, LLM_BASE_URL unset)."
    return {"answer": why, "abstained": True, "citations": [], "model_calls": 0}
