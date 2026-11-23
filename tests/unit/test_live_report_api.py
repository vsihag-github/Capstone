"""The stored report, its route and the follow-up route, with a hand-made store (no simulator)."""

import json
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from rca.agent.store import InvestigationStore
from rca.console.app import app
from rca.core.clock import FakeClock


@pytest.fixture
def store(tmp_path):
    store = InvestigationStore(tmp_path / "investigator.db", FakeClock(datetime(2026, 1, 1, tzinfo=UTC)))
    assert store.start("INV-1", "1")
    return store


@pytest.fixture
def client(store, monkeypatch):
    previous = app.state.investigations
    app.state.investigations = store
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    yield TestClient(app)
    app.state.investigations = previous


def test_only_a_running_investigation_can_finish_and_the_report_round_trips(store):
    with pytest.raises(ValueError):
        store.finish("INV-1", "No confirmed drop", "{}")  # still queued
    assert store.claim("INV-1")
    store.finish("INV-1", "No confirmed drop", json.dumps({"outcome": "no_confirmed_drop"}))
    row = store.get("INV-1")
    assert row["state"] == "completed" and row["outcome"] == "No confirmed drop"
    assert store.report_for("INV-1") == {"outcome": "no_confirmed_drop"}
    assert store.events_after(0, "INV-1")[-1]["type"] == "investigation_completed"
    assert store.start("INV-2", "1")  # a finished investigation no longer blocks a new one for the incident


def test_report_route_is_404_until_the_investigation_has_a_report(client, store):
    assert client.get("/api/investigations/INV-1/report").status_code == 404
    assert client.get("/api/investigations/INV-x/report").status_code == 404
    store.claim("INV-1")
    store.finish("INV-1", "No confirmed drop", json.dumps({"outcome": "no_confirmed_drop"}))
    assert client.get("/api/investigations/INV-1/report").json() == {"outcome": "no_confirmed_drop"}


def test_plan_route_is_404_without_a_report(client):
    assert client.get("/api/investigations/INV-1/plan").status_code == 404


def test_followup_is_honest_about_needing_the_model(client):
    body = client.post("/api/investigations/INV-1/followup", json={"question": "Why did it drop?"}).json()
    assert body["abstained"] is True and body["citations"] == [] and body["model_calls"] == 0
    assert "need the language model" in body["answer"]
