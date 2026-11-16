# EC-H1 (group H, built in step 4 and 10): Reporter name empty, shorter than 2 or longer than 60 characters
#   after trimming
# Required behaviour: The form shows the reason; nothing is created
import pytest
from fastapi.testclient import TestClient

from incident_fixture import open_service
from rca.console.app import app


def form(**changes) -> dict:
    good = {"name": "Neha", "category": "apparel", "device": "android", "query": "all", "started_at": "2026-01-08T12:05:00Z",
            "noticed": "fewer add-to-carts", "idempotency_key": "key"}  # fmt: skip
    return {**good, **changes}


@pytest.mark.parametrize(
    ("name", "reason"),
    [("", "Enter your name"), ("   ", "Enter your name"), ("a", "at least 2"), (" a ", "at least 2"), ("x" * 61, "at most 60")],
)
def test_ec_h1(synthetic_history, tmp_path, name, reason):
    """A name that is empty, shorter than 2 or longer than 60 characters after trimming: the form shows the reason and nothing is
    created."""
    service = open_service(tmp_path, synthetic_history)
    client = TestClient(app)
    response = client.post("/api/reports", json=form(name=name))
    assert response.status_code == 422
    (error,) = response.json()["errors"]
    assert error["field"] == "name" and reason in error["message"]
    assert client.get("/api/incidents").json() == [] and service.store.events() == []
    assert client.post("/api/reports", json=form(name="  Jo  ")).status_code == 201  # two characters after trimming is enough
