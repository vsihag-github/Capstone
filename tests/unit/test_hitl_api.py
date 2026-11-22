# ruff: noqa: E501
"""The approval routes the Streamlit screens call, over the real admin routes."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from tests.unit.test_hitl import make_plan  # noqa: F401  (same plan as the lifecycle tests)

from rca.core.clock import FakeClock
from rca.remediation.api import build_router
from rca.remediation.approval import Remediator, ShopTarget
from rca.remediation.audit import AuditLog
from rca.shop import admin


@pytest.fixture
def api(tmp_path, world):
    world.ranker_new_version({"popularity_weight": 2.0}, None, "operator", "boost", True)
    shop = FastAPI()
    shop.include_router(admin.router)
    shop.state.world = world
    plan = make_plan()
    remediator = Remediator(
        AuditLog(tmp_path / "a.db", FakeClock()),
        ShopTarget("http://127.0.0.1", http=TestClient(shop)),
        lambda: {"ranker_version": "v42"},
    )
    remediator.record_proposal(plan)
    app = FastAPI()
    app.include_router(build_router(remediator, lambda iid: plan if iid == "INV-1" else None))
    return TestClient(app), plan, world


def test_full_flow_over_http(api):
    client, plan, world = api
    view = client.get("/api/investigations/INV-1/plan").json()
    assert view["status"] == "proposed" and view["approve_phrase"] == f"APPROVE {plan.hash[:8]}" and view["steps"][0]["risk"]
    assert (
        client.post("/api/investigations/INV-1/approve", json={"approver": "Asha", "typed": view["approve_phrase"]}).json()[
            "status"
        ]
        == "approved"
    )
    assert client.post("/api/investigations/INV-1/execute").json()["status"] == "executed" and world.ranker_version_of() == "v41"
    done = client.post("/api/investigations/INV-1/undo", json={"approver": "Asha", "typed": view["undo_phrase"]}).json()
    assert done["status"] == "undone" and world.ranker_version_of() == "v42"
    assert [r["event"] for r in done["audit"]] == ["proposed", "approved", "executed", "undone"]


def test_refusals_are_409_with_a_safe_message(api):
    client, _, world = api
    response = client.post("/api/investigations/INV-1/approve", json={"approver": "Asha", "typed": "yes"})
    assert response.status_code == 409 and response.json()["detail"]["code"] == "phrase"
    assert client.post("/api/investigations/INV-1/execute").status_code == 409 and world.ranker_version_of() == "v42"


def test_unknown_investigation_has_no_plan(api):
    client, _, _ = api
    assert client.get("/api/investigations/NOPE/plan").status_code == 404
    assert client.post("/api/investigations/NOPE/execute").status_code == 404
