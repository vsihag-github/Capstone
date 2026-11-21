"""Read-only investigation pages and resumable event stream; no approval routes yet."""

import json
from collections import deque
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, StreamingResponse

from rca.agent.store import InvestigationStore
from rca.core.clock import RealClock
from rca.core.web import make_templates

router = APIRouter()
templates = make_templates(Path(__file__).parent / "templates")


def store_of(request: Request) -> InvestigationStore:
    store = getattr(request.app.state, "investigations", None)
    if store is None:
        raise HTTPException(503, "Investigation store is not ready.")
    return store


@router.get("/investigations", response_class=HTMLResponse)
def list_investigations(request: Request):
    store = store_of(request)
    return templates.TemplateResponse(
        request,
        "investigations.html",
        {
            "banner": None,
            "rows": store.list_investigations(),
            "reviews": store.reviews_pending(),
            "selected": None,
            "events": [],
            "evidence": {},
            "notice": "The checklist worker collects read-only evidence, labels signals and re-tests detector data; "
            "diagnosis, human decisions and remediation are not implemented.",
        },
    )


def trace_rows(events: list[dict], evidence: dict[str, dict]) -> list[dict]:
    """Pair persisted tool requests with results; preserve legacy/orphan events as history."""
    pending: dict[str, deque[dict]] = {}
    trace = []
    started = False
    for event in events:
        kind, data = event["type"], event["data"]
        if kind == "investigation_started":
            trace.append({**event, "duplicate_start": started})
            started = True
            continue
        if kind == "tool_called":
            pending.setdefault(data.get("tool", ""), deque()).append(event)
            continue
        if kind == "tool_result":
            call = pending.get(data.get("tool", ""))
            request = call.popleft() if call else None
            trace.append({**event, "request": request, "result": evidence.get(data.get("evidence_id"))})
        else:
            trace.append(event)
    for calls in pending.values():
        for request in calls:
            trace.append({**request, "missing_result": True})
    return sorted(trace, key=lambda event: event["seq"])


@router.get("/investigations/{investigation_id}", response_class=HTMLResponse)
def detail(request: Request, investigation_id: str):
    store = store_of(request)
    row = store.get(investigation_id)
    if row is None:
        raise HTTPException(404, "Investigation not found")
    events = [{**event, "data": json.loads(event["payload"])} for event in store.events_after(0, investigation_id)]
    evidence = {item["id"]: json.loads(item["record"]) for item in store.evidence_for(investigation_id)}
    return templates.TemplateResponse(
        request,
        "investigations.html",
        {
            "banner": None,
            "rows": store.list_investigations(),
            "reviews": store.reviews_pending(),
            "selected": row,
            "events": trace_rows(events, evidence),
            "evidence": evidence,
            "notice": "Evidence collection is not a diagnosis. No validated verdict or remediation is available. "
            "Human review requests are read-only until the demo decision controls are built.",
        },
    )


@router.get("/events/investigation/{investigation_id}")
async def stream_events(request: Request, investigation_id: str):
    store = store_of(request)
    if store.get(investigation_id) is None:
        raise HTTPException(404, "Investigation not found")
    raw = request.headers.get("last-event-id", "0")
    try:
        cursor = max(0, int(raw))
    except ValueError:
        raise HTTPException(400, "Last-Event-ID must be an integer") from None

    async def stream():
        nonlocal cursor
        while not await request.is_disconnected():
            events = store.events_after(cursor, investigation_id)
            for event in events:
                cursor = event["seq"]
                payload = json.dumps({"type": event["type"], "payload": json.loads(event["payload"])})
                yield f"id: {cursor}\nevent: update\ndata: {payload}\n\n"
            if not events:
                yield ": keep-alive\n\n"
            await RealClock().sleep(15)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
