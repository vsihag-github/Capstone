"""Investigation trace, resumable event stream, and explicit unverified local human response."""

import json
import re
import secrets
from collections import deque
from ipaddress import ip_address
from pathlib import Path

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse

from rca.agent.store import InvestigationStore
from rca.core.clock import RealClock
from rca.core.config import get_settings
from rca.core.web import make_templates

router = APIRouter()
templates = make_templates(Path(__file__).parent / "templates")
REVIEW_TOKEN = secrets.token_urlsafe(32)  # per-process form nonce; no external browser can submit a blind POST


def store_of(request: Request) -> InvestigationStore:
    store = getattr(request.app.state, "investigations", None)
    if store is None:
        raise HTTPException(503, "Investigation store is not ready.")
    return store


def overview(request: Request, store: InvestigationStore) -> dict:
    """Display order is independent of immutable investigation and detector IDs."""
    rows = store.list_investigations()
    for number, row in enumerate(reversed(rows), start=1):
        row["display_number"] = number
    service = getattr(request.app.state, "incidents", None)
    active = []
    if service is not None:
        for incident in service.store.incidents(("waiting", "reported")):
            alarms = service.store.alarms(incident["id"])
            active.append({"id": incident["id"], "title": incident["title"], "state": incident["state"],
                           "last_activity": incident["last_activity"], "alarm_count": len(alarms),
                           "investigation_id": next((row["id"] for row in rows
                                                     if row["incident_id"] == str(incident["id"])), None)})
    return {"rows": rows, "active_incidents": active}


@router.get("/investigations", response_class=HTMLResponse)
def list_investigations(request: Request):
    store = store_of(request)
    return templates.TemplateResponse(
        request,
        "investigations.html",
        {
            "banner": None,
            **overview(request, store),
            "reviews": store.reviews_pending(),
            "selected": None,
            "events": [],
            "evidence": {},
            "notice": "The checklist collects evidence and re-tests detector data. Reviewer notes are unverified; "
            "a validated diagnosis and remediation are not implemented.",
        },
    )


def safe_review_note(note: str) -> str:
    """Never display a pasted key/command in a review trace (the stored record remains append-only)."""
    if re.search(r"(?i)(api[_-]?key|bearer\s|password|token\s*=|secret\s*=)", note):
        return "[Review note hidden: may contain credentials. Rotate any exposed key; configure the model locally.]"
    return note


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


def model_attempts(events: list[dict]) -> list[dict]:
    """Summarize saved ranking revisions; an attempt event is not proof of an HTTP call."""
    attempts: dict[int, dict] = {}
    for event in events:
        kind, data = event["type"], event["data"]
        if kind not in ("model_call_started", "model_call_finished", "ranking_proposed"):
            continue
        revision = data.get("revision")
        if not isinstance(revision, int):
            continue
        attempt = attempts.setdefault(revision, {"revision": revision, "purpose": "rank_causes", "finished": False})
        if kind == "model_call_started":
            attempt["purpose"] = data.get("purpose", "rank_causes")
        elif kind == "model_call_finished":
            attempt["finished"] = True
            attempt["error"] = data.get("error")
        elif kind == "ranking_proposed":
            proposal = data.get("proposal", {})
            attempt["candidates"] = [
                {"cause": item.get("cause"), "confidence": item.get("confidence")}
                for item in proposal.get("candidates", []) if isinstance(item, dict)
            ]
            attempt["abstain"] = proposal.get("abstain", False)
            attempt["validation_errors"] = data.get("validation_errors", [])
    return [attempts[key] for key in sorted(attempts)]


@router.get("/investigations/{investigation_id}", response_class=HTMLResponse)
def detail(request: Request, investigation_id: str):
    store = store_of(request)
    row = store.get(investigation_id)
    if row is None:
        raise HTTPException(404, "Investigation not found")
    events = [{**event, "data": json.loads(event["payload"])} for event in store.events_after(0, investigation_id)]
    for event in events:
        if event["type"] == "review_responded":
            event["data"]["note"] = safe_review_note(event["data"]["note"])
    evidence = {item["id"]: json.loads(item["record"]) for item in store.evidence_for(investigation_id)}
    try:
        settings = get_settings()
        model_configured, model_config_error = settings.llm_configured, None
    except ValueError as exc:
        model_configured, model_config_error = False, str(exc)
    return templates.TemplateResponse(
        request,
        "investigations.html",
        {
            "banner": None,
            **overview(request, store),
            "reviews": store.reviews_pending(),
            "selected": row,
            "events": trace_rows(events, evidence),
            "model_attempts": model_attempts(events),
            "evidence": evidence,
            "review_token": REVIEW_TOKEN,
            "latest_event_seq": events[-1]["seq"] if events else 0,
            "can_retry_model": row["state"] == "awaiting_human_review" and row["model_calls"] == 0
            and any(event["type"] == "review_responded" for event in events)
            and not any(event["type"] in ("model_retry_requested", "ranking_proposed") for event in events)
            and [event["data"].get("error") for event in events if event["type"] == "model_call_finished"]
            == ["language model not configured"],
            "model_configured": model_configured,
            "model_config_error": model_config_error,
            "notice": "Evidence collection is not a diagnosis. Reviewer notes are unverified; "
            "there is no validated verdict or remediation.",
        },
    )


def verify_local_review_form(request: Request, review_token: str) -> None:
    """Local demo only: prevent remote/forged requests, not a replacement for authentication."""
    try:
        local = (
            request.client is not None and ip_address(request.client.host).is_loopback
            and ip_address(request.url.hostname or "").is_loopback
        )
    except ValueError:
        local = False
    origin = request.headers.get("origin")
    if not local or not secrets.compare_digest(review_token, REVIEW_TOKEN) or (
        origin is not None and origin.rstrip("/") != str(request.base_url).rstrip("/")
    ):
        raise HTTPException(403, "Local reviewer form required")


@router.post("/investigations/{investigation_id}/review")
def respond_to_review(
    request: Request, investigation_id: str, reviewer: str = Form(...), note: str = Form(...),
    decision: str = Form(...), expected_event_seq: int = Form(...), review_token: str = Form(...),
):
    """Local demo review: preserve the human response, not an unvalidated cause."""
    verify_local_review_form(request, review_token)
    store = store_of(request)
    try:
        accepted = store.respond_to_review(investigation_id, reviewer, note, decision, expected_event_seq)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    if not accepted:
        raise HTTPException(409, "Review no longer pending or trace changed; refresh before responding")
    return RedirectResponse(request.url_for("detail", investigation_id=investigation_id), status_code=303)


@router.post("/investigations/{investigation_id}/retry-model")
def retry_model(request: Request, investigation_id: str, expected_event_seq: int = Form(...), review_token: str = Form(...)):
    """Explicit reviewer retry request; worker waits for local model settings, not note text."""
    verify_local_review_form(request, review_token)
    store = store_of(request)
    if not store.request_model_retry(investigation_id, expected_event_seq):
        raise HTTPException(409, "Only a reviewed, pre-network configuration failure can be retried once; refresh")
    return RedirectResponse(request.url_for("detail", investigation_id=investigation_id), status_code=303)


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
                data = json.loads(event["payload"])
                if event["type"] == "review_responded":
                    data["note"] = safe_review_note(data["note"])
                payload = json.dumps({"type": event["type"], "payload": data})
                yield f"id: {cursor}\nevent: update\ndata: {payload}\n\n"
            if not events:
                yield ": keep-alive\n\n"
            await RealClock().sleep(15)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
