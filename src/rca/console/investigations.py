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
    incidents = getattr(request.app.state, "incidents", None)
    if incidents is not None:
        # One indexed read for all rows; a marker alone never earns a provisional badge.
        with incidents.store.connect() as db:
            signals = {item[0] for item in db.execute(
                "SELECT DISTINCT e.incident_id FROM events e JOIN incidents i ON i.id=e.incident_id "
                "WHERE e.kind='early_signal' AND i.alert_time IS NULL AND i.state='waiting'"
            )}
        for row in rows:
            row["early_signal"] = int(row["incident_id"]) in signals
    for number, row in enumerate(reversed(rows), start=1):
        row["display_number"] = number
    return {"rows": rows}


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
            "groups": [],
            "evidence": {},
            "notice": "The checklist collects evidence and re-tests detector data. Validated rankings can yield "
            "an inconclusive evidence report; confirmed-cause diagnosis and remediation are not implemented.",
        },
    )


def safe_review_note(note: str) -> str:
    """Never display a pasted key/command in a review trace (the stored record remains append-only)."""
    if re.search(r"(?i)(api[_-]?key|bearer\s|password|token\s*=|secret\s*=)", note):
        return "[Review note hidden: may contain credentials. Rotate any exposed key; configure the model locally.]"
    return note


def trace_groups(trace: list[dict]) -> list[dict]:
    """Collapse adjacent repetitive events without reordering or dropping the audit trace."""
    groups: list[dict] = []
    for event in trace:
        kind = event["type"]
        group_kind = (
            "tools" if kind in ("tool_result", "tool_called") else
            "signals" if kind == "evidence_labelled" else
            "waiting" if kind == "waiting_for_retest" or
            (kind == "retest_result" and event["data"].get("status") == "waiting") else None
        )
        if group_kind and groups and groups[-1]["kind"] == group_kind:
            groups[-1]["events"].append(event)
        else:
            groups.append({"kind": group_kind, "events": [event]})
    for group in groups:
        if group["kind"] == "tools":
            failures = sum(event["type"] == "tool_called" or
                           not event.get("result") or event["result"].get("status") != "ok"
                           for event in group["events"])
            group["title"] = f"Tool calls · {len(group['events'])} recorded · {failures} not OK"
        elif group["kind"] == "signals":
            counts = {label: sum(event["data"].get("label") == label for event in group["events"])
                      for label in ("supports", "contradicts", "neutral", "unavailable")}
            group["title"] = (f"Signal labels · {len(group['events'])} checked · "
                              f"{counts['supports']} support · {counts['contradicts']} contradict · "
                              f"{counts['neutral']} neutral · {counts['unavailable']} unavailable")
        elif group["kind"] == "waiting":
            group["title"] = f"Re-test waiting updates · {len(group['events'])}"
    return groups


def reading_view(events: list[dict], evidence: dict[str, dict]) -> dict:
    """Presentation-only milestones. Keep every raw event in the expandable technical trace."""
    filtered = {event["data"].get("revision"): event["data"] for event in events
                if event["type"] == "ranking_filtered"}
    proposals = []
    for event in events:
        if event["type"] != "ranking_proposed":
            continue
        data = event["data"]
        revision = data.get("revision", len(proposals))
        proposals.append({
            "removed": filtered.get(revision, {}).get("removed", []),
            "revision": revision,
            "candidates": data.get("proposal", {}).get("candidates", []),
            "abstain": data.get("proposal", {}).get("abstain", False),
            "uncertainty": data.get("proposal", {}).get("uncertainty", ""),
            "errors": data.get("validation_errors", []),
        })
    labelled = [event["data"] for event in events if event["type"] == "evidence_labelled"]
    retests = [event["data"] for event in events if event["type"] == "retest_result"]
    exchanges = [event["data"] for event in events if event["type"] == "model_http_exchange"]
    return {
        "proposals": proposals,
        "labels": {label: sum(item.get("label") == label for item in labelled)
                   for label in ("supports", "contradicts", "neutral", "unavailable")},
        "retest": retests[-1] if retests else None,
        "tool_errors": sum(item.get("status") != "ok" for item in evidence.values()),
        "network_retries": sum(item.get("outcome") != "ok" for item in exchanges),
        "network_successes": sum(item.get("outcome") == "ok" for item in exchanges),
        "validated": any(event["type"] == "ranking_validated" for event in events),
        "validated_order": next((event["data"].get("order", []) for event in reversed(events)
                                 if event["type"] == "ranking_validated"), []),
        "historical_hints": with_labelled_queries(next((event["data"] for event in reversed(events)
                                                         if event["type"] == "historical_hints_result"), None)),
        "stop_reason": next((event["data"].get("reason") for event in reversed(events)
                             if event["type"] in ("review_requested", "incomplete")), None),
    }


def with_labelled_queries(hints: dict | None) -> dict | None:
    """The historical-hints record with `queries` as [{text, source}], whichever shape it was stored in.

    `source` is "original" (built by code) or "llm" (suggested by the model). Records written before sources were kept hold
    one joined `query` string or plain strings; their source is None, shown as "not recorded", never guessed.
    """
    if not hints:
        return None
    stored = hints.get("queries") or ([hints["query"]] if hints.get("query") else [])
    labelled = []
    for item in stored:
        text, source = (item.get("text"), item.get("source")) if isinstance(item, dict) else (item, None)
        if text:
            labelled.append({"text": str(text), "source": source if source in ("original", "llm") else None})
    return {**hints, "queries": labelled}


def trace_rows(events: list[dict], evidence: dict[str, dict]) -> list[dict]:
    """Pair saved tool/model requests with results; retain legacy/orphan events."""
    pending: dict[str, deque[dict]] = {}
    model_exchanges: list[dict] = []
    trace = []
    started = False
    for event in events:
        kind, data = event["type"], event["data"]
        if kind == "model_http_exchange":
            model_exchanges.append(event)
            continue  # the network record belongs beside its workflow completion
        if kind == "model_call_finished" and model_exchanges:
            trace.append({**event, "exchanges": [item["data"] for item in model_exchanges]})
            model_exchanges.clear()
            continue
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
    for exchange in model_exchanges:
        trace.append({**exchange, "unmatched_exchange": True})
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
    for event in events:
        if event["type"] == "review_responded":
            event["data"]["note"] = safe_review_note(event["data"]["note"])
    evidence = {item["id"]: json.loads(item["record"]) for item in store.evidence_for(investigation_id)}
    incident_service = getattr(request.app.state, "incidents", None)
    incident = incident_service.store.get(int(row["incident_id"])) if incident_service else None
    early_signal = next((item for item in reversed(incident_service.store.events(incident["id"]))
                         if item["kind"] == "early_signal"), None) if incident else None
    trace = trace_rows(events, evidence)
    repeated_starts = [event for event in trace if event.get("duplicate_start")]
    visible_trace = [event for event in trace if not event.get("duplicate_start")]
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
            "early_signal": early_signal if incident and incident["alert_time"] is None else None,
            "groups": trace_groups(visible_trace),
            "reading": reading_view(events, evidence),
            "repeated_starts": repeated_starts,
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
            "notice": "Evidence collection and ranked hypotheses are not a confirmed diagnosis. "
            "Historical hints are not incident evidence; remediation requires separate validation.",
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
