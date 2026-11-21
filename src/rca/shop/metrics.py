"""Read-only, three-hour shop telemetry view. No sealed truth or in-memory funnel counts."""

import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse

from rca.core.web import make_templates
from rca.shop.storefront import _front
from rca.telemetry import reader
from rca.telemetry.schema import MINUTE_FIELDS

router = APIRouter()
templates = make_templates(Path(__file__).parent / "templates")


def history(path, now, *, hours: int = 3, bucket_minutes: int = 5, session_window_minutes: float = 5, min_minutes: int = 4):
    """Include 2/3 hours ending in the current bucket; never turn absent minutes into zero observations.

    Session-attributed and event-attributed values have different settling times. An
    individual partial bucket is visible as provisional, but summary totals use only
    complete, final buckets of the appropriate type.
    """
    if hours not in (2, 3):
        raise ValueError("history supports two or three hours")
    now = reader.naive_utc(now)
    end = reader.floor_to(now, bucket_minutes) + timedelta(minutes=bucket_minutes)
    start = end - timedelta(hours=hours)
    try:
        with closing(reader.open_read_only(path)) as db:
            db.execute("BEGIN")  # one WAL snapshot for counts, coverage and writer watermark
            buckets = reader.buckets(db, start, end, bucket_minutes)
            minutes = dict(db.execute(
                "SELECT substr(minute, 1, 16), 1 FROM minute_agg WHERE minute >= ? AND minute < ? GROUP BY minute",
                (start.isoformat(timespec="minutes"), end.isoformat(timespec="minutes")),
            ))
            flush = db.execute("SELECT value FROM ingest_status WHERE key='last_flush'").fetchone()
    except (OSError, sqlite3.OperationalError):
        return {"as_of": now.isoformat(), "hours": hours, "bucket_minutes": bucket_minutes,
                "last_flush": None, "stale": True, "buckets": [], "summary": None}

    last_flush = flush[0] if flush else None
    try:
        flushed_at = reader.naive_utc(datetime.fromisoformat(last_flush)) if last_flush else None
    except ValueError:
        flushed_at = None
    rows = []
    session_totals = dict.fromkeys(MINUTE_FIELDS, 0)
    event_totals = dict.fromkeys(MINUTE_FIELDS, 0)
    final_session = final_event = 0
    gaps = 0
    for bucket in buckets:
        covered = sum((bucket.start + timedelta(minutes=minute)).isoformat(timespec="minutes") in minutes
                      for minute in range(bucket_minutes))
        gap = covered < min_minutes
        session_final = reader.is_final(bucket.end, now, session_window_minutes, True) and (
            flushed_at is not None and flushed_at >= reader.final_at(bucket.end, session_window_minutes, True)
        )
        event_final = reader.is_final(bucket.end, now, session_window_minutes, False) and (
            flushed_at is not None and flushed_at >= reader.final_at(bucket.end, session_window_minutes, False)
        )
        if gap:
            gaps += 1
        if not gap and session_final:
            final_session += 1
            for key in ("sess_started", "sess_click", "sess_atc"):
                session_totals[key] += bucket.counts[key]
        if not gap and event_final:
            final_event += 1
            for key in MINUTE_FIELDS[3:]:
                event_totals[key] += bucket.counts[key]
        rows.append({
            "start": bucket.start.isoformat(timespec="minutes"), "covered_minutes": covered,
            "status": "gap" if gap else "final" if session_final else "provisional",
            "session_final": session_final and not gap, "event_final": event_final and not gap,
            "counts": None if gap else bucket.counts,
            "kpi": None if gap or not session_final else bucket.value("kpi"),
            "click_share": None if gap or not session_final else bucket.value("click_share"),
            "cart_per_click": None if gap or not session_final else bucket.value("cart_per_click"),
            "checkout_start_rate": None if gap or not event_final else bucket.value("checkout_start_rate"),
            "checkout_completion_rate": None if gap or not event_final else bucket.value("checkout_completion_rate"),
            "timeout_rate": None if gap or not event_final else bucket.value("timeout_rate"),
        })
    def ratio(top, bottom, totals):
        return totals[top] / totals[bottom] if totals[bottom] else None
    summary = {
        "final_session_buckets": final_session, "final_event_buckets": final_event, "gap_buckets": gaps,
        "sessions": session_totals["sess_started"] if final_session else None,
        "searches": event_totals["ev_searches"] if final_event else None,
        "clicks": event_totals["ev_clicks"] if final_event else None,
        "carts": event_totals["ev_carts"] if final_event else None,
        "checkout_starts": event_totals["ev_checkout_starts"] if final_event else None,
        "orders": event_totals["ev_orders"] if final_event else None,
        "kpi": ratio("sess_atc", "sess_started", session_totals) if final_session else None,
        "click_share": ratio("sess_click", "sess_started", session_totals) if final_session else None,
        "cart_per_click": ratio("sess_atc", "sess_click", session_totals) if final_session else None,
        "checkout_start_rate": ratio("ev_checkout_starts", "ev_carts", event_totals) if final_event else None,
        "checkout_completion_rate": ratio("ev_orders", "ev_checkout_starts", event_totals) if final_event else None,
        "timeout_rate": ratio("ev_timeouts", "ev_searches", event_totals) if final_event else None,
    }
    age_seconds = (now - flushed_at).total_seconds() if flushed_at else None
    return {"as_of": now.isoformat(timespec="seconds"), "hours": hours, "bucket_minutes": bucket_minutes,
            "last_flush": last_flush, "stale": age_seconds is None or age_seconds > 60,
            "buckets": rows, "summary": summary}


@router.get("/store/metrics", response_class=HTMLResponse)
def metrics_page(request: Request):
    _front(request)
    return templates.TemplateResponse(request, "metrics.html", {"program": "world", "banner": None})


@router.get("/shop/metrics/history")
def metrics_history(request: Request, hours: int = Query(default=3, ge=2, le=3)):
    front = _front(request)
    spec = front.world.spec
    return history(front.world.telemetry.path, front.world.clock.now(), hours=hours,
                   bucket_minutes=spec.shop.time.bucket_minutes,
                   session_window_minutes=spec.shop.time.session_window_minutes,
                   min_minutes=spec.thresholds.gap_rules.min_minutes_present)
