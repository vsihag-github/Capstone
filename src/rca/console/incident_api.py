"""The incident API (plan step 4): reports in, incidents, events and monitor states out.

Handlers are `async`: the calls are tiny, and the loop and the handlers then run one at a time on the event loop.
"""

from ipaddress import ip_address
from typing import Annotated

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from rca.detector.incidents import IncidentManager
from rca.detector.reports import ReportRefused
from rca.detector.service import IncidentService

router = APIRouter(prefix="/api")


def service_of(request: Request) -> IncidentService:
    service = getattr(request.app.state, "incidents", None)
    if service is None:
        raise HTTPException(503, "The incident store is not open yet.")
    return service


def incident_view(service: IncidentService, incident: dict, position: int | None = None) -> dict:
    """What a list or a card shows: the slices collapsed beyond six, who reported, the place in the queue."""
    reporters = [r["reporter_name"] for r in service.store.reports(incident["id"])]
    provisional = next((event for event in reversed(service.store.events(incident["id"]))
                        if event["kind"] == "early_signal"), None)
    return {
        **{
            k: incident[k]
            for k in ("id", "state", "source", "title", "metric", "metrics", "opened_at", "closed_at", "related_to")
        },
        "estimated_onset": incident["estimated_onset"],
        "alert_time": incident["alert_time"],
        "slices": IncidentManager.summarise_slices(incident),
        "reported_by": reporters,
        "queue_position": position,
        "early_signal": provisional if incident["alert_time"] is None else None,
    }


@router.post("/reports")
async def post_report(request: Request, body: Annotated[dict, Body()]):
    service = service_of(request)
    try:
        outcome = service.submit_report(body)
    except ReportRefused as refused:  # nothing was created
        errors = [{"field": e.field, "message": e.message} for e in refused.errors]
        return JSONResponse({"errors": errors}, status_code=422)
    incident = service.store.get(outcome.incident_id)
    place = {i["id"]: i["position"] for i in service.manager.queue()}.get(outcome.incident_id)
    view = {"action": outcome.action, "incident": incident_view(service, incident, place)}
    return JSONResponse(view, status_code=200 if outcome.action == "duplicate" else 201)


@router.get("/incidents")
async def list_incidents(request: Request, state: str | None = None):
    service = service_of(request)
    places = {i["id"]: i["position"] for i in service.manager.queue()}
    chosen = service.store.incidents() if state is None else service.store.incidents((state,))
    return [incident_view(service, i, places.get(i["id"])) for i in reversed(chosen)]  # newest first


@router.get("/incidents/{incident_id}")
async def get_incident(request: Request, incident_id: int):
    service = service_of(request)
    incident = service.store.get(incident_id)
    if incident is None:
        raise HTTPException(404, f"There is no incident {incident_id}.")
    place = {i["id"]: i["position"] for i in service.manager.queue()}.get(incident_id)
    return {
        **incident_view(service, incident, place),
        "last_activity": incident["last_activity"],
        "latest_event_id": service.store.latest_event_id(incident_id),
        "all_slices": incident["slices"],
        "alarms": service.store.alarms(incident_id),
        "reports": service.store.reports(incident_id),
        "events": service.store.events(incident_id),
    }


class ManualClose(BaseModel):
    reason: str = Field(min_length=3, max_length=300)
    expected_last_activity: str
    expected_event_id: int


@router.post("/manual-incidents/{incident_id}/close")
async def close_incident(request: Request, incident_id: int, body: ManualClose):
    """CLI-only, loopback-only manual closure; never reset the shop or the detector's monitor state."""
    try:
        local = request.client is not None and ip_address(request.client.host).is_loopback
    except ValueError:
        local = False
    if not local or request.headers.get("origin") or request.headers.get("x-rca-operator") != "cli":
        raise HTTPException(403, "Manual incident closure is available only to the local operator CLI")
    service = service_of(request)
    try:
        closed = service.manager.close_selected(
            incident_id, service.now(), body.reason, body.expected_last_activity, body.expected_event_id
        )
    except ValueError as error:
        raise HTTPException(409, str(error)) from None
    if closed is None:
        raise HTTPException(404, f"There is no incident {incident_id}.")
    return {"id": incident_id, "state": closed["state"], "closed_at": closed["closed_at"],
            "warning": "Monitor alarms and stored investigations are unchanged. A monitor must clear before it can alert again."}


@router.get("/events")
async def list_events(request: Request, after: int = 0, limit: int = 200, incident_id: int | None = None):
    return service_of(request).store.events(incident_id, after=after, limit=min(limit, 1000))


@router.get("/monitors")
async def list_monitors(request: Request):
    service = service_of(request)
    return {"detector_running": service.detector is not None, "monitors": service.monitors()}
