"""Local operator closure is explicit, selected, versioned and append-only."""

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from incident_fixture import alarm, make_manager
from rca.cli import main
from rca.console.app import app
from rca.core.clock import FakeClock
from rca.core.spec import load_spec
from rca.detector.service import IncidentService


def test_close_endpoint_requires_local_cli_and_fresh_activity(tmp_path):
    manager = make_manager(tmp_path)
    incident = manager.handle_alarm(alarm("all"))
    service = IncidentService(manager.store, manager, FakeClock(datetime(2026, 1, 8, 13, tzinfo=UTC)), load_spec())
    app.state.incidents = service
    client = TestClient(app, client=("127.0.0.1", 50000))
    route = f"/api/operator/incidents/{incident.incident_id}/close"
    body = {
        "reason": "presenter ending this demo",
        "expected_last_activity": manager.store.get(incident.incident_id)["last_activity"],
        "expected_event_id": manager.store.events(incident.incident_id)[-1]["id"],
    }
    try:
        assert client.post(route, json=body).status_code == 403
        remote = TestClient(app, client=("192.0.2.10", 50000))
        assert remote.post(route, json=body, headers={"X-RCA-Operator": "cli"}).status_code == 403
        blocked = client.post(route, json=body, headers={"X-RCA-Operator": "cli", "Origin": "http://example.test"})
        assert blocked.status_code == 403
        assert client.post(route, json={**body, "expected_last_activity": "stale"},
                           headers={"X-RCA-Operator": "cli"}).status_code == 409
        assert client.post(route, json={**body, "expected_event_id": 0},
                           headers={"X-RCA-Operator": "cli"}).status_code == 409
        assert client.post(route, json=body, headers={"X-RCA-Operator": "cli"}).status_code == 200
        assert client.get(f"/api/incidents/{incident.incident_id}").json()["state"] == "closed"
        assert client.post(route, json=body, headers={"X-RCA-Operator": "cli"}).status_code == 409
    finally:
        app.state.incidents = None


def test_cli_previews_without_post_and_requires_reason(monkeypatch, capsys):
    import httpx

    from rca import close_incident

    paths = []

    def respond(request):
        paths.append((request.method, request.url.path))
        return httpx.Response(200, json={"state": "waiting", "title": "Test incident",
                                         "last_activity": "2026-01-08T12:00:00", "latest_event_id": 1})

    real_client = httpx.Client
    monkeypatch.setattr(close_incident.httpx, "Client", lambda **kwargs: real_client(
        **kwargs, transport=httpx.MockTransport(respond)))
    assert main(["close-incident", "4"]) == 0
    assert [method for method, _ in paths] == ["GET"]
    assert "Preview only" in capsys.readouterr().out
    assert main(["close-incident", "4", "--confirm"]) == 2
