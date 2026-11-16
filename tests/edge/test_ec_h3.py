# EC-H3 (group H, built in step 4 and 10): Start time older than 24 hours or before the data begins
# Required behaviour: Refused with a message
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from incident_fixture import open_service
from rca.console.app import app

BODY = {"name": "Neha", "category": "all", "device": "all", "query": "all", "noticed": "something else", "idempotency_key": "k"}


def test_ec_h3(synthetic_history, tmp_path):
    """A start time older than 24 hours, or before the data begins, is refused with a message, and nothing is created."""
    service = open_service(tmp_path, synthetic_history)  # 12:20 on the 8th; the data began a week earlier
    client = TestClient(app)
    old = client.post("/api/reports", json={**BODY, "started_at": "2026-01-07T12:19:00Z"})
    assert old.status_code == 422 and "24 hours" in old.json()["errors"][0]["message"]
    assert (
        client.post("/api/reports", json={**BODY, "started_at": "2026-01-07T12:20:00Z", "idempotency_key": "j"}).status_code
        == 201
    )

    early = open_service(tmp_path / "early", synthetic_history, now=datetime(2026, 1, 1, 6, 0, tzinfo=UTC))  # six hours of data
    before_data = client.post(
        "/api/reports", json={**BODY, "started_at": "2025-12-31T23:00:00Z"}
    )  # inside 24 hours, before the data
    assert before_data.status_code == 422 and "no data before 2026-01-01 00:00" in before_data.json()["errors"][0]["message"]
    assert early.store.incidents() == [] and len(service.store.incidents()) == 1  # nothing was created by a refusal
