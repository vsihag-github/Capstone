"""Detector incidents become durable queue entries, not pretend diagnoses."""

import sqlite3
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from incident_fixture import alarm, make_manager
from rca.agent.queue import enqueue_waiting
from rca.agent.store import InvestigationStore
from rca.console.app import app
from rca.core.clock import FakeClock
from rca.core.spec import load_spec
from rca.detector.service import IncidentService


def test_existing_incident_is_queued_once_across_restarts(tmp_path):
    manager = make_manager(tmp_path)
    incident_id = manager.handle_alarm(alarm("all")).incident_id
    clock = FakeClock(datetime(2026, 1, 8, 12, 20, tzinfo=UTC))
    store = InvestigationStore(tmp_path / "investigator.db", clock)
    service = IncidentService(manager.store, manager, clock, load_spec())
    assert enqueue_waiting(service, store) == [f"INV-{incident_id}"]
    assert enqueue_waiting(service, store) == []
    assert enqueue_waiting(service, InvestigationStore(tmp_path / "investigator.db", clock)) == []
    row = store.get(f"INV-{incident_id}")
    assert row["state"] == "queued" and row["tool_calls"] == 0 and row["report"] is None
    assert [e["type"] for e in store.events_after(0, f"INV-{incident_id}")] == ["investigation_queued"]
    previous = app.state.investigations
    app.state.investigations = store
    try:
        page = TestClient(app).get("/investigations")
        assert page.status_code == 200 and "Queued — not yet running" in page.text
        assert f"INV-{incident_id}" in page.text
        # Older queued rows already have this misleading event. Render it truthfully,
        # without rewriting an append-only audit record.
        with sqlite3.connect(tmp_path / "investigator.db") as db:
            db.execute(
                "INSERT INTO investigation_events(time,scope,scope_id,type,payload) VALUES (?,?,?,?,?)",
                (clock.now().isoformat(), "investigation", f"INV-{incident_id}", "investigation_started", "{}"),
            )
        detail = TestClient(app).get(f"/investigations/INV-{incident_id}")
        assert "Investigation queued (legacy event label; not started)" in detail.text
        assert "investigation started" not in detail.text
    finally:
        app.state.investigations = previous


def test_handoff_keeps_oldest_first_and_leaves_existing_work_alone(tmp_path):
    manager = make_manager(tmp_path)
    first = manager.handle_alarm(alarm("device:ios", 0)).incident_id
    second = manager.handle_alarm(alarm("device:android", 30)).incident_id
    clock = FakeClock(datetime(2026, 1, 8, 12, 50, tzinfo=UTC))
    store = InvestigationStore(tmp_path / "investigator.db", clock)
    service = IncidentService(manager.store, manager, clock, load_spec())
    assert enqueue_waiting(service, store) == [f"INV-{first}", f"INV-{second}"]
    store.checkpoint(f"INV-{first}", "checks", [], tool_calls=0)
    assert enqueue_waiting(service, store) == []
    assert store.get(f"INV-{first}")["state"] == "running"
    assert store.get(f"INV-{second}")["state"] == "queued"
    with pytest.raises(ValueError, match="different incident"):
        store.start(f"INV-{first}", str(second))
