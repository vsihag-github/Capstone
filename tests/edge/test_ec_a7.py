# EC-A7 (group A, built in step 4): Fewer than 7 days of history (fresh start)
# Required behaviour: The detector shows "learning, no alerts yet"
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from incident_fixture import SPEC, open_service
from rca.console.app import app
from telemetry_fixture import START, Fault, make_history


def test_ec_a7(tmp_path):
    """Fewer than seven days of history: every monitor says it is learning and nothing alerts, even through a catastrophe."""
    young = make_history(tmp_path / "young.db", SPEC, days=3, seed=5, fault=Fault(start=START + timedelta(days=2), cart=0.5))
    service = open_service(tmp_path, young, now=datetime(2026, 1, 4, 0, 0, 5, tzinfo=UTC))
    service.loop.tick()
    shown = TestClient(app).get("/api/monitors").json()["monitors"]
    assert len(shown) == 14 and {(m["status"], m["detail"]) for m in shown} == {("learning", "learning, no alerts yet")}
    assert service.store.incidents() == [] and TestClient(app).get("/api/incidents").json() == []  # a halving, and not a sound
