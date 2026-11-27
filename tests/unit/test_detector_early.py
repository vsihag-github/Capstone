"""Five-minute, telemetry-based provisional signal; never a confirmed detector alarm."""

import sqlite3
from datetime import UTC, timedelta

from fastapi.testclient import TestClient

from incident_fixture import SPEC, make_loop
from rca.console.app import app
from rca.detector.early import check
from telemetry_fixture import START, Fault, copy_of, replace_from


def _loop(synthetic_history, tmp_path, fault=None):
    injected = (START + timedelta(days=7, hours=12)).replace(tzinfo=UTC)
    path = copy_of(synthetic_history, tmp_path / "early.db")
    if fault:
        replace_from(path, SPEC, injected.replace(tzinfo=None), 60, seed=12, fault=fault)
    loop = make_loop(path, tmp_path, injected + timedelta(minutes=4))
    episode = loop.manager.open_injected_episode(1, injected.replace(tzinfo=None))
    loop.detector.begin_episode(injected)
    return loop, path, injected, episode


def _flush(path, at):
    with sqlite3.connect(path) as db:
        db.execute("INSERT OR REPLACE INTO ingest_status VALUES ('last_flush', ?)", (at.isoformat(),))


def test_provisional_signal_at_five_minutes_is_once_only_and_does_not_trigger_investigation(synthetic_history, tmp_path):
    onset = START + timedelta(days=7, hours=12)
    loop, path, injected, episode = _loop(synthetic_history, tmp_path, Fault(start=onset, cart=0.5))
    _flush(path, injected + timedelta(minutes=5))
    assert check(loop.detector, injected, injected + timedelta(minutes=4)) is None
    loop.tick()
    assert not [event for event in loop.manager.store.events(episode) if event["kind"] == "early_signal"]
    loop.clock.advance(60)
    assert loop.tick() == []
    signals = [event for event in loop.manager.store.events(episode) if event["kind"] == "early_signal"]
    assert len(signals) == 1
    assert loop.manager.store.get(episode)["trigger_bucket"] is None
    assert loop.manager.store.alarms(episode) == []
    previous = app.state.incidents
    from rca.detector.service import IncidentService
    app.state.incidents = IncidentService(loop.manager.store, loop.manager, loop.clock, SPEC, detector=loop.detector)
    try:
        response = TestClient(app).get(f"/api/incidents/{episode}")
        assert response.status_code == 200
        assert response.json()["early_signal"]["detail"]["provisional"] is True
        assert response.json()["alert_time"] is None
    finally:
        app.state.incidents = previous
    loop.tick()
    assert len([event for event in loop.manager.store.events(episode) if event["kind"] == "early_signal"]) == 1


def test_no_drop_or_missing_published_minutes_never_raise_provisional_signal(synthetic_history, tmp_path):
    loop, path, injected, episode = _loop(synthetic_history, tmp_path)
    _flush(path, injected + timedelta(minutes=4))
    loop.clock.advance(60)
    assert loop.tick() == []
    assert not [event for event in loop.manager.store.events(episode) if event["kind"] == "early_signal"]
    # A writer can flush with a missing minute: never invent zero conversions.
    with sqlite3.connect(path) as db:
        db.execute("DELETE FROM minute_agg WHERE minute=?", ((injected + timedelta(minutes=2)).strftime('%Y-%m-%dT%H:%M'),))
    _flush(path, injected + timedelta(minutes=5))
    loop.tick()
    assert not [event for event in loop.manager.store.events(episode) if event["kind"] == "early_signal"]
