# EC-H4 (group H, built in step 4): A report for an area that overlaps an open incident inside the 15-minute
#   merge window
# Required behaviour: It joins the open incident (shown as "reported by NAME"); no second investigation
from fastapi.testclient import TestClient

from incident_fixture import alarm, open_service
from rca.console.app import app


def test_ec_h4(synthetic_history, tmp_path):
    """A report for an area that overlaps an open incident inside the 15-minute window joins it, shown as "reported by NAME", and
    there is no second incident (so no second investigation)."""
    service = open_service(tmp_path, synthetic_history)  # 12:20; the apparel alarm below alerted at 12:10
    opened = service.manager.handle_alarm(alarm("category:apparel", minutes=0)).incident_id
    client = TestClient(app)
    body = {
        "name": "Priya",
        "category": "apparel",
        "device": "android",
        "query": "all",
        "started_at": "2026-01-08T12:05:00Z",
        "noticed": "fewer add-to-carts",
        "idempotency_key": "k",
    }  # fmt: skip  (apparel on Android: not one of the 14 monitors)
    response = client.post("/api/reports", json=body)
    assert response.status_code == 201 and response.json()["action"] == "joined"
    incidents = client.get("/api/incidents").json()
    assert (
        [i["id"] for i in incidents] == [opened]
        and incidents[0]["reported_by"] == ["Priya"]
        and incidents[0]["state"] == "waiting"
    )
    assert [i for i in incidents if i["queue_position"]] == incidents[:1]  # one place in the queue, not two
