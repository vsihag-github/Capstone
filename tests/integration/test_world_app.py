"""The world app end to end: start-up, no catalog, inject, fix through the admin API, reset (plan step 2, "done when")."""

from fastapi.testclient import TestClient

from rca.core.spec import load_spec
from rca.shop.app import app

CL01_POPULARITY = next(i for i in load_spec().checklist.incident if i.id == "CL-01").faults[0].knobs["popularity_weight"]


def inject(client, label):
    return client.post("/operator/inject", json={"incident": label})


def fix(client, path, body, key):
    return client.post(path, json={**body, "approver": "Asha"}, headers={"Idempotency-Key": key})


def test_without_a_catalog_the_app_starts_and_says_what_to_run(data_dir):
    with TestClient(app) as client:
        assert client.get("/healthz").json()["status"] == "ok"
        assert "rca build-catalog" in client.get("/").text
        assert client.get("/operator/incidents").status_code == 503
        assert client.post("/operator/reset").status_code == 503
        body = {"to_version": "v41", "expected_current": "v42", "approver": "Asha"}
        assert client.post("/admin/ranker/rollback", json=body, headers={"Idempotency-Key": "k"}).status_code == 503


def test_the_incidents_are_listed_previewed_and_unknown_ones_refused(shop):
    rows = shop.get("/operator/incidents").json()
    assert len(rows) == 13 and rows[0]["id"] == "CL-01"
    plan = shop.get("/operator/preview/CL-01").json()
    assert plan["changes"][0]["what"].startswith("Ranker config changes") and plan["decoys"]
    assert shop.get("/operator/preview/CL-99").status_code == 404
    assert inject(shop, "CL-99").status_code == 404


def test_inject_then_fix_through_the_admin_api_then_reset(shop, monkeypatch):
    assert inject(shop, "CL-01").status_code == 200
    state = shop.app.state.world
    assert state.ranker_version_of() == "v42" and state.settings_for("home")["popularity_weight"] == CL01_POPULARITY
    assert inject(shop, "CL-02").status_code == 409  # one at a time
    response = fix(shop, "/admin/ranker/rollback", {"to_version": "v41", "expected_current": "v42"}, "fix-1")
    assert response.status_code == 200 and state.ranker_version_of() == "v41"
    assert shop.post("/operator/reset").json()["reset"] is True
    assert state.snapshot() == state.baseline()
    refused = inject(shop, "CL-02")
    assert refused.status_code == 409 and "settling" in refused.text
    from datetime import timedelta

    from rca.telemetry.changelog import stamp

    telemetry = shop.app.state.world.telemetry
    original = telemetry.last_episode
    earlier = stamp(shop.app.state.operator.clock.now() - timedelta(minutes=5))
    monkeypatch.setattr(telemetry, "last_episode", lambda: (1, earlier, "reset"))
    assert inject(shop, "CL-02").status_code == 200
    monkeypatch.setattr(telemetry, "last_episode", original)


def test_markers_are_available_only_in_demo_mode(shop, monkeypatch):
    inject(shop, "CL-01")
    assert shop.get("/operator/markers").status_code == 404
    monkeypatch.setenv("RCA_DEMO_MODE", "1")
    markers = shop.get("/operator/markers").json()
    assert markers[0]["label"] == "CL-01" and markers[0]["end"] is None


def test_nothing_investigator_facing_returns_the_truth(shop):
    inject(shop, "CL-02")
    for path in ("/", "/healthz", "/operator/incidents", "/operator/preview/CL-02"):
        text = shop.get(path).text
        assert "TRUTH-" not in text and "scoring_label" not in text and "root_cause" not in text, path
