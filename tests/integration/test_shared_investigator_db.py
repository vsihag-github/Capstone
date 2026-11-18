"""Detector and investigation event streams must coexist in the same SQLite file."""

import sqlite3
from datetime import UTC, datetime

import pytest

from rca.agent.store import InvestigationStore
from rca.detector.store import Store


def test_agent_first_does_not_hide_incident_events(tmp_path):
    path = tmp_path / "investigator.db"
    agent = InvestigationStore(path)
    assert agent.start("INV-1", "INC-1")
    incident_store = Store(path)
    with incident_store.connect(write=True) as db:
        incident_store.log(db, datetime(2026, 1, 1, tzinfo=UTC), "monitor_suppressed", None, monitor="all")
    assert incident_store.events()[0]["kind"] == "monitor_suppressed"
    assert agent.events_after(0, "INV-1")[0]["type"] == "investigation_started"
    with sqlite3.connect(path) as db, pytest.raises(sqlite3.DatabaseError, match="append-only"):
        db.execute("DELETE FROM investigation_events")


def test_incident_first_does_not_hide_investigation_events(tmp_path):
    path = tmp_path / "investigator.db"
    incident_store = Store(path)
    agent = InvestigationStore(path)
    assert agent.start("INV-1", "INC-1")
    assert agent.events_after(0, "INV-1")
    assert incident_store.events() == []


def test_existing_step8_event_rows_are_migrated_without_loss(tmp_path):
    path = tmp_path / "investigator.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE events (seq INTEGER PRIMARY KEY, time TEXT, scope TEXT, scope_id TEXT, type TEXT, payload TEXT)")
        db.execute("INSERT INTO events VALUES (1, '2026-01-01', 'investigation', 'INV-1', 'notice', '{}')")
    agent = InvestigationStore(path)
    assert agent.events_after(0, "INV-1")[0]["type"] == "notice"
    incident_store = Store(path)
    with incident_store.connect(write=True) as db:
        incident_store.log(db, datetime(2026, 1, 1, tzinfo=UTC), "monitor_resumed", None)
    assert len(incident_store.events()) == 1
    assert len(agent.events_after(0, "INV-1")) == 1
    # The migration must be safe to repeat when both owners open on the next restart.
    assert len(InvestigationStore(path).events_after(0, "INV-1")) == 1
