"""The world app end to end: start-up, no catalog, inject, fix through the admin API, reset (plan step 2, "done when")."""

import shutil

import pytest
from fastapi.testclient import TestClient

from rca.shop.app import app


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("RCA_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("RCA_DEMO_MODE", raising=False)
    return tmp_path / "data"


@pytest.fixture
def shop(data_dir, small_catalog_path):
    data_dir.mkdir(parents=True)
    shutil.copy(small_catalog_path, data_dir / "catalog.db")
    with TestClient(app) as client:
        yield client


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
    plan = shop.get("/operator/incidents/CL-01/preview").json()
    assert plan["changes"][0]["what"].startswith("Ranker config changes") and plan["decoys"]
    assert shop.get("/operator/incidents/CL-99/preview").status_code == 404
    assert shop.post("/operator/incidents/CL-99/inject").status_code == 404


def test_inject_then_fix_through_the_admin_api_then_reset(shop):
    assert shop.post("/operator/incidents/CL-01/inject").status_code == 200
    state = shop.app.state.world
    assert state.ranker_version_of() == "v42" and state.settings_for("home")["popularity_weight"] == 2.0
    assert shop.post("/operator/incidents/CL-02/inject").status_code == 409  # one at a time
    response = fix(shop, "/admin/ranker/rollback", {"to_version": "v41", "expected_current": "v42"}, "fix-1")
    assert response.status_code == 200 and state.ranker_version_of() == "v41"
    assert shop.post("/operator/reset").json()["reset"] is True
    assert state.snapshot() == state.baseline()
    assert shop.post("/operator/incidents/CL-02/inject").status_code == 200


def test_markers_are_available_only_in_demo_mode(shop, monkeypatch):
    shop.post("/operator/incidents/CL-01/inject")
    assert shop.get("/operator/markers").status_code == 404
    monkeypatch.setenv("RCA_DEMO_MODE", "1")
    markers = shop.get("/operator/markers").json()
    assert markers[0]["label"] == "CL-01" and markers[0]["end"] is None


def test_nothing_investigator_facing_returns_the_truth(shop):
    shop.post("/operator/incidents/CL-02/inject")
    for path in ("/", "/healthz", "/operator/incidents", "/operator/incidents/CL-02/preview"):
        text = shop.get(path).text
        assert "TRUTH-" not in text and "scoring_label" not in text and "root_cause" not in text, path
