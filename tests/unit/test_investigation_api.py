"""The read-only JSON view of investigations that the Streamlit front end uses."""

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from rca.agent.store import InvestigationStore
from rca.console.app import app
from rca.core.clock import FakeClock


def client_with(tmp_path):
    store = InvestigationStore(tmp_path / "investigator.db", FakeClock(datetime(2026, 1, 1, tzinfo=UTC)))
    assert store.start("INV-1", "INC-1")
    store.event("INV-1", "step_started", {"step": "checks"})
    return store


def test_list_and_detail_are_json_and_never_leak_the_raw_payload_column(tmp_path):
    store = client_with(tmp_path)
    previous = app.state.investigations
    app.state.investigations = store
    try:
        client = TestClient(app)
        rows = client.get("/api/investigations").json()["investigations"]
        assert [row["id"] for row in rows] == ["INV-1"]
        detail = client.get("/api/investigations/INV-1").json()
        assert detail["investigation"]["id"] == "INV-1"
        assert [event["type"] for event in detail["trace"]][-1] == "step_started"
        assert all("payload" not in event for event in detail["trace"])
        assert detail["llm"] == {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0}  # no model was called: say so
        assert client.get("/api/investigations/unknown").status_code == 404
    finally:
        app.state.investigations = previous


def test_the_api_says_503_until_the_store_is_ready():
    previous = app.state.investigations
    app.state.investigations = None
    try:
        assert TestClient(app).get("/api/investigations").status_code == 503
    finally:
        app.state.investigations = previous
