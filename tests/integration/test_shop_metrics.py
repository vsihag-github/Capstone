"""Published three-hour dashboard: real telemetry, finality and gaps; no synthetic chart data."""

from datetime import datetime

import pytest

from rca.shop.metrics import history
from rca.telemetry.schema import METRICS_SCHEMA


def _row(db, minute, *, sessions=0, searched=0, carted=0, clicks=0, carts=0, orders=0):
    db.execute(
        "INSERT INTO minute_agg (minute,qtype,category,device,sess_started,sess_click,sess_atc,"
        "ev_searches,ev_clicks,ev_carts,ev_checkout_starts,ev_orders) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (minute.isoformat(timespec="minutes"), "head", "home", "web", sessions, clicks, carted,
         searched, clicks, carts, carts, orders),
    )


def test_metrics_use_final_buckets_and_do_not_invent_gaps(tmp_path):
    import sqlite3

    path = tmp_path / "telemetry.db"
    now = datetime(2026, 1, 2, 12, 13)
    with sqlite3.connect(path) as db:
        db.executescript(METRICS_SCHEMA)
        for minute in range(4):
            _row(db, datetime(2026, 1, 2, 12, minute), sessions=2, searched=3, clicks=1, carts=1, carted=1)
        for minute in range(5, 9):
            _row(db, datetime(2026, 1, 2, 12, minute), sessions=2, searched=3, clicks=1, carts=1, carted=1, orders=1)
        for minute in range(10, 13):
            _row(db, datetime(2026, 1, 2, 12, minute), sessions=2, searched=3)
        db.execute("INSERT INTO ingest_status VALUES ('last_flush', ?)", (now.isoformat(),))
    result = history(path, now)
    assert result["hours"] == 3 and len(result["buckets"]) == 36
    first, second, third = result["buckets"][-3:]
    assert first["status"] == "final" and first["kpi"] == 0.5
    assert second["status"] == "provisional" and second["kpi"] is None
    assert second["event_final"] and second["checkout_start_rate"] == 1
    assert third["status"] == "gap" and third["counts"] is None and third["kpi"] is None
    assert result["summary"]["sessions"] == 8  # the second bucket is still settling
    assert result["summary"]["searches"] == 24  # completed event buckets are already final
    assert result["summary"]["kpi"] == 0.5
    assert result["summary"]["gap_buckets"] == 34
    assert result["stale"] is False
    assert history(path, now, hours=2)["hours"] == 2
    with sqlite3.connect(path) as db:
        db.execute("UPDATE ingest_status SET value=? WHERE key='last_flush'", (datetime(2026, 1, 2, 12, 6).isoformat(),))
    delayed = history(path, now)
    assert delayed["buckets"][-3]["kpi"] is None  # counts exist but were flushed before the session settled
    assert delayed["buckets"][-2]["event_final"] is False
    assert delayed["summary"]["final_session_buckets"] == 0
    assert delayed["stale"] is True
    with pytest.raises(ValueError):
        history(path, now, hours=5)


def test_missing_telemetry_is_unavailable_not_zero(tmp_path):
    result = history(tmp_path / "missing.db", datetime(2026, 1, 2, 12))
    assert result["buckets"] == [] and result["summary"] is None and result["stale"] is True


def test_metrics_page_and_api_are_read_only(shop):
    response = shop.get("/store/metrics")
    assert response.status_code == 200
    assert 'id="conversion-chart"' in response.text
    assert 'src="/static/vendor/chart.umd.js"' in response.text
    assert "Recorder" in response.text and "telemetry.db" in response.text
    payload = shop.get("/shop/metrics/history", params={"hours": 2}).json()
    assert payload["hours"] == 2 and len(payload["buckets"]) == 24
    assert payload["summary"]["gap_buckets"] >= 0
    assert shop.get("/shop/metrics/history", params={"hours": 5}).status_code == 422
