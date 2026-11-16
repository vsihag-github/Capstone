# EC-H6 (group H, built in step 4): Many reports at once (for example 10 in a minute)
# Required behaviour: All accepted; overlapping ones merge; the rest queue oldest first with the position shown
#   (P3)
from fastapi.testclient import TestClient

from incident_fixture import open_service
from rca.console.app import app

AREAS = (
    [{"category": "apparel"}] * 5 + [{"category": "toys", "device": "web"}] * 3 + [{"category": "beauty", "device": "ios"}] * 2
)


def test_ec_h6(synthetic_history, tmp_path):
    """Ten reports in a minute: all accepted, overlapping ones merge, the rest queue oldest first with the position shown."""
    service = open_service(tmp_path, synthetic_history)
    client = TestClient(app)
    for number, area in enumerate(AREAS):
        service.clock.advance(5)
        body = {"name": f"Reporter {number}", "device": "all", "query": "all", "started_at": "2026-01-08T12:05:00Z",
                "noticed": "fewer add-to-carts", "idempotency_key": f"key-{number}", **area}  # fmt: skip
        assert client.post("/api/reports", json=body).status_code == 201  # every one accepted
    queue = sorted(client.get("/api/incidents").json(), key=lambda i: i["queue_position"])
    assert [i["queue_position"] for i in queue] == [1, 2, 3]  # three incidents, in order
    assert [len(i["reported_by"]) for i in queue] == [5, 3, 2]  # the overlapping reports merged, none was lost
    assert [i["slices"]["shown"][0].split(" / ")[0] for i in queue] == ["category apparel", "category toys", "category beauty"]
    assert [i["opened_at"] for i in queue] == sorted(i["opened_at"] for i in queue)  # oldest first
