"""HTTP face of the approval flow, for the Streamlit screens. Mount with `app.include_router(build_router(...))`.

Routes (all under /api/investigations/{investigation_id}):
    GET  /plan      the plan, its status, the phrases to type, and its audit rows; 404 when the investigation has no plan
    POST /approve   {"approver": str, "typed": str}
    POST /execute   {}                       runs only a plan that has a current approval
    POST /undo      {"approver": str, "typed": str}
A refusal is HTTP 409 with {"detail": {"error": <safe message>, "code": <machine code>}}; the refusal is in the audit log too.
`plan_for` maps an investigation id to its recorded proposal (None when there is none); the integrator supplies it.
"""

from collections.abc import Callable

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from rca.remediation.approval import Refused, Remediator, approval_phrase, undo_phrase
from rca.remediation.plan import Proposal, plan_id


class Typed(BaseModel):
    approver: str
    typed: str


def plan_view(remediator: Remediator, plan: Proposal) -> dict:
    return {
        "plan_id": plan_id(plan),
        "hash": plan.hash,
        "status": remediator.status(plan),
        "approve_phrase": approval_phrase(plan),
        "undo_phrase": undo_phrase(plan),
        "steps": [
            {
                "n": s.n,
                "cause": s.cause,
                "action": s.action,
                "target": s.target,
                "expected_effect": s.expected_effect,
                "risk": s.risk,
                "undo": s.undo,
                "rationale": list(s.rationale),
            }
            for s in plan.steps
        ],
        "audit": [
            {"time": r["time"], "actor": r["actor"], "event": r["event"]} for r in remediator.audit.entries(plan_id(plan))
        ],
    }


def build_router(remediator: Remediator, plan_for: Callable[[str], Proposal | None]) -> APIRouter:
    router = APIRouter(prefix="/api/investigations/{investigation_id}")

    def need(investigation_id: str) -> Proposal:
        plan = plan_for(investigation_id)
        if plan is None:
            raise HTTPException(404, {"error": "this investigation has no remediation plan"})
        return plan

    def guarded(action: Callable[[], object]):
        try:
            return action()
        except Refused as refusal:
            raise HTTPException(409, {"error": str(refusal), "code": refusal.code}) from None

    @router.get("/plan")
    def get_plan(investigation_id: str):
        return plan_view(remediator, need(investigation_id))

    @router.post("/approve")
    def approve(investigation_id: str, body: Typed):
        plan = need(investigation_id)
        guarded(lambda: remediator.approve(plan, body.approver, body.typed))
        return plan_view(remediator, plan)

    @router.post("/execute")
    def execute(investigation_id: str):
        plan = need(investigation_id)
        guarded(lambda: remediator.execute(plan))
        return plan_view(remediator, plan)

    @router.post("/undo")
    def undo(investigation_id: str, body: Typed):
        plan = need(investigation_id)
        guarded(lambda: remediator.undo(plan, body.approver, body.typed))
        return plan_view(remediator, plan)

    return router
