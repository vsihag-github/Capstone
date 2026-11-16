# EC-H8 (group H, built in step 4 and 10): The submit button pressed twice
# Required behaviour: One incident (idempotency key)
from fastapi.testclient import TestClient

from incident_fixture import open_service
from rca.console.app import app


def test_ec_h8(synthetic_history, tmp_path):
    """The submit button pressed twice: one incident (the idempotency key), and the second answer is the first one's incident."""
    service = open_service(tmp_path, synthetic_history)
    client = TestClient(app)
    body = {"name": "Neha", "category": "toys", "device": "all", "query": "all", "started_at": "2026-01-08T12:05:00Z",
            "noticed": "fewer add-to-carts", "idempotency_key": "one-click"}  # fmt: skip
    first, second = client.post("/api/reports", json=body), client.post("/api/reports", json=body)
    assert (first.status_code, second.status_code) == (201, 200) and second.json()["action"] == "duplicate"
    assert first.json()["incident"]["id"] == second.json()["incident"]["id"]
    assert len(client.get("/api/incidents").json()) == 1 and len(service.store.reports(first.json()["incident"]["id"])) == 1
    assert (
        client.post("/api/reports", json={**body, "idempotency_key": "another-click"}).json()["action"] == "joined"
    )  # a new key is new
