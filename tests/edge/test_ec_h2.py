# EC-H2 (group H, built in step 4 and 10): Start time in the future
# Required behaviour: Refused with a message; the time picker also prevents it
from fastapi.testclient import TestClient

from incident_fixture import open_service
from rca.console.app import app


def test_ec_h2(synthetic_history, tmp_path):
    """A start time in the future is refused with a message and nothing is created. (The time picker preventing it: step 10.)"""
    service = open_service(tmp_path, synthetic_history)  # the clock is at 12:20 on the 8th
    client = TestClient(app)
    body = {
        "name": "Neha",
        "category": "all",
        "device": "all",
        "query": "all",
        "noticed": "something else",
        "idempotency_key": "k",
    }
    refused = client.post("/api/reports", json={**body, "started_at": "2026-01-08T12:21:00Z"})
    assert refused.status_code == 422 and "future" in refused.json()["errors"][0]["message"]
    assert client.get("/api/incidents").json() == [] and service.store.events() == []
    assert (
        client.post("/api/reports", json={**body, "started_at": "2026-01-08T12:20:00Z"}).status_code == 201
    )  # now is not the future
