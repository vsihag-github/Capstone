"""The operator routes (/operator/...): list, preview and inject incidents, reset the shop (plan step 2).

For the presenter and for the test harness. The shop binds to 127.0.0.1 only. The markers route shows when incidents began and
ended, which is truth: it exists only in demo mode and answers 404 otherwise.
"""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from rca.core.config import get_settings
from rca.shop.operator import IncidentActive, Operator, UnknownIncident

router = APIRouter(prefix="/operator")


def _operator(request: Request) -> Operator:
    operator = getattr(request.app.state, "operator", None)
    if operator is None:
        raise HTTPException(503, {"error": "the shop is not running: there is no catalog (run `rca build-catalog`)"})
    return operator


@router.get("/incidents")
def list_incidents(request: Request):
    return _operator(request).incidents()


@router.get("/preview/{label}")
def preview(request: Request, label: str):
    try:
        return _operator(request).preview(label)
    except UnknownIncident:
        raise HTTPException(404, {"error": f"no incident {label!r} in the checklist"}) from None


class InjectRequest(BaseModel):
    incident: str


@router.post("/inject")
def inject(request: Request, body: InjectRequest):
    label = body.incident
    try:
        return _operator(request).inject(label)
    except UnknownIncident:
        raise HTTPException(404, {"error": f"no incident {label!r} in the checklist"}) from None
    except IncidentActive as error:
        raise HTTPException(409, {"error": str(error)}) from None


@router.post("/reset")
def reset(request: Request):
    return _operator(request).reset()


class PauseRequest(BaseModel):
    paused: bool


@router.post("/simulator/pause")
def simulator_pause(request: Request, body: PauseRequest):
    """Stop (or restart) the arrival of new shoppers. Those under way finish. For tests and for the demo."""
    simulator = getattr(request.app.state, "simulator", None)
    if simulator is None:
        raise HTTPException(409, {"error": "there is no simulator running (it is off, or there is no catalog)"})
    simulator.paused = body.paused
    return {"paused": simulator.paused, "active_shoppers": simulator.active}


@router.get("/markers")
def markers(request: Request):
    if not get_settings().demo_mode:
        raise HTTPException(404, {"error": "markers are available in demo mode only"})
    return _operator(request).markers()
