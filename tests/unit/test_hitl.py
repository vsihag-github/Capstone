# ruff: noqa: E501
"""Human in the loop (T18): approve, execute, undo, stale plan refused, tampered plan refused, on the real admin routes."""

import dataclasses

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from rca.core.clock import FakeClock
from rca.core.spec import get_spec
from rca.remediation import shop_actions
from rca.remediation.approval import Refused, Remediator, ShopTarget, approval_phrase, load_plan, undo_phrase
from rca.remediation.audit import AuditLog
from rca.remediation.plan import Step, propose, recompute_hash
from rca.shop import admin


@pytest.fixture
def shop_client(world):
    app = FastAPI()
    app.include_router(admin.router)
    app.state.world = world
    return TestClient(app)


def report():
    return {
        "incident_id": "INC-1",
        "outcome": "ranking",
        "incomplete": False,
        "retest": {"status": "confirmed"},
        "claims": {"C1": {"evidence_id": "E1"}},
        "causes": [{"cause": "ranking", "level": "High", "claim_ids": ["C1"]}],
    }


@pytest.fixture
def broken(world):
    """The ranker regressed from v41 to v42: the situation the plan is for."""
    world.ranker_new_version({"popularity_weight": 2.0}, None, "operator", "boost", True)
    assert world.ranker_version_of() == "v42"
    return world


def make_plan():
    return propose(
        report(),
        get_spec(),
        fingerprint={"ranker_version": "v42"},
        verified_active={"ranking": True},
        targets={"ranking": {"target": "ranker v42 to v41", "params": {"expected_current": "v42", "to_version": "v41"}}},
    )


@pytest.fixture
def rig(tmp_path, broken, shop_client):
    state = {"fingerprint": {"ranker_version": "v42"}}
    audit = AuditLog(tmp_path / "audit.db", FakeClock())
    target = ShopTarget("http://127.0.0.1:8100", http=shop_client)
    remediator = Remediator(audit, target, lambda: dict(state["fingerprint"]))
    plan = make_plan()
    remediator.record_proposal(plan)
    return type("Rig", (), {"remediator": remediator, "plan": plan, "audit": audit, "world": broken, "state": state})


def events(rig):
    return [row["event"] for row in rig.audit.entries("INC-1:v1")]


def test_approve_execute_and_undo_round_trip(rig):
    plan, rem = rig.plan, rig.remediator
    rem.approve(plan, "Asha", approval_phrase(plan))
    results = rem.execute(plan)
    assert rig.world.ranker_version_of() == "v41" and results[0]["change_id"]
    change = rig.world.telemetry.change(results[0]["change_id"])
    assert change.author == "remediation:Asha"
    rem.undo(plan, "Asha", undo_phrase(plan))
    assert rig.world.ranker_version_of() == "v42"
    assert events(rig) == ["proposed", "approved", "executed", "undone"]
    assert rem.status(plan) == "undone"


def test_a_wrong_typed_phrase_does_not_approve(rig):
    with pytest.raises(Refused) as error:
        rig.remediator.approve(rig.plan, "Asha", "yes")
    assert error.value.code == "phrase" and rig.remediator.status(rig.plan) == "proposed"
    assert events(rig)[-1] == "approval_refused"
    with pytest.raises(Refused):  # the phrase of another plan (a different hash) does not bind this one
        rig.remediator.approve(rig.plan, "Asha", "APPROVE 00000000")


def test_nothing_runs_without_approval(rig):
    with pytest.raises(Refused) as error:
        rig.remediator.execute(rig.plan)
    assert error.value.code == "not_approved" and rig.world.ranker_version_of() == "v42"


def test_short_approver_name_is_refused(rig):
    with pytest.raises(Refused, match="name"):
        rig.remediator.approve(rig.plan, "A", approval_phrase(rig.plan))


def test_stale_plan_is_refused_at_approval(rig):
    rig.state["fingerprint"] = {"ranker_version": "v43"}
    with pytest.raises(Refused) as error:
        rig.remediator.approve(rig.plan, "Asha", approval_phrase(rig.plan))
    assert error.value.code == "stale"


def test_plan_that_goes_stale_after_approval_is_refused_at_execution(rig):
    rig.remediator.approve(rig.plan, "Asha", approval_phrase(rig.plan))
    rig.state["fingerprint"] = {"ranker_version": "v43"}
    with pytest.raises(Refused) as error:
        rig.remediator.execute(rig.plan)
    assert error.value.code == "stale" and rig.world.ranker_version_of() == "v42"


def test_shop_guard_is_a_third_line_when_the_fingerprint_lies(rig):
    """The fingerprint callback says nothing changed, but the shop's own value moved: the shop answers 409 and nothing is applied."""
    rig.remediator.approve(rig.plan, "Asha", approval_phrase(rig.plan))
    rig.world.ranker_new_version({"popularity_weight": 3.0}, None, "someone", "another change", True)
    before = rig.world.ranker_version_of()
    with pytest.raises(Refused) as error:
        rig.remediator.execute(rig.plan)
    assert error.value.code == "shop_refused" and rig.world.ranker_version_of() == before
    assert events(rig)[-1] == "partially_executed" and rig.remediator.status(rig.plan) == "partial"


def test_tampered_plan_is_refused_at_approval(rig):
    evil = dataclasses.replace(
        rig.plan, steps=(dataclasses.replace(rig.plan.steps[0], params={"expected_current": "v42", "to_version": "v1"}),)
    )
    with pytest.raises(Refused) as error:
        rig.remediator.approve(evil, "Asha", approval_phrase(evil))
    assert error.value.code == "tampered"


def test_plan_tampered_after_approval_is_refused_at_execution(rig):
    rig.remediator.approve(rig.plan, "Asha", approval_phrase(rig.plan))
    rig.plan.steps[0].params["to_version"] = "v1"  # the params dict is mutable: the hash check is what protects it
    assert recompute_hash(rig.plan) != rig.plan.hash
    with pytest.raises(Refused) as error:
        rig.remediator.execute(rig.plan)
    assert error.value.code == "tampered" and rig.world.ranker_version_of() == "v42"


def test_approval_for_one_plan_does_not_authorise_another(rig):
    rig.remediator.approve(rig.plan, "Asha", approval_phrase(rig.plan))
    other = dataclasses.replace(rig.plan, hash="f" * 64)
    with pytest.raises(Refused):
        rig.remediator.execute(other)


def test_cannot_execute_twice_or_undo_twice(rig):
    plan, rem = rig.plan, rig.remediator
    rem.approve(plan, "Asha", approval_phrase(plan))
    rem.execute(plan)
    with pytest.raises(Refused):
        rem.execute(plan)
    rem.undo(plan, "Asha", undo_phrase(plan))
    with pytest.raises(Refused) as error:
        rem.undo(plan, "Asha", undo_phrase(plan))
    assert error.value.code == "state"


def test_undo_needs_its_own_typed_phrase(rig):
    plan, rem = rig.plan, rig.remediator
    rem.approve(plan, "Asha", approval_phrase(plan))
    rem.execute(plan)
    with pytest.raises(Refused) as error:
        rem.undo(plan, "Asha", approval_phrase(plan))
    assert error.value.code == "phrase" and rig.world.ranker_version_of() == "v41"


def test_the_audit_log_is_append_only_and_records_refusals(rig):
    import sqlite3

    with pytest.raises(Refused):
        rig.remediator.approve(rig.plan, "Asha", "nope")
    with sqlite3.connect(rig.audit.path) as db, pytest.raises(sqlite3.DatabaseError, match="append only"):
        db.execute("DELETE FROM audit_log")
    row = rig.audit.entries("INC-1:v1")[-1]
    assert row["event"] == "approval_refused" and row["plan_hash"] == rig.plan.hash


def test_a_recorded_plan_reloads_with_the_same_hash(rig):
    loaded = load_plan(rig.audit, "INC-1:v1")
    assert loaded == rig.plan and recompute_hash(loaded) == loaded.hash
    assert load_plan(rig.audit, "nope") is None


def test_only_the_demo_shop_is_a_valid_target(shop_client):
    for url in ("https://shop.example.com", "http://10.0.0.5:8100", "http://prod.internal"):
        with pytest.raises(Refused) as error:
            ShopTarget(url, http=shop_client)
        assert error.value.code == "not_demo_shop"
    assert ShopTarget("http://shop:8100", http=shop_client)


def test_the_shop_not_answering_stops_the_run(tmp_path, broken):
    import httpx

    def down(request):
        raise httpx.ConnectError("refused")

    audit = AuditLog(tmp_path / "a.db", FakeClock())
    rem = Remediator(
        audit,
        ShopTarget("http://127.0.0.1", http=httpx.Client(transport=httpx.MockTransport(down))),
        lambda: {"ranker_version": "v42"},
    )
    plan = make_plan()
    rem.record_proposal(plan)
    rem.approve(plan, "Asha", approval_phrase(plan))
    with pytest.raises(Refused, match="refused step 1"):
        rem.execute(plan)


# ---- every action maps to a route and back ---------------------------------------------------------------------------------------
def step(action, **params):
    return Step(1, "c", action, "t", params, ("C1",), "e", "Low", "u")


CASES = [
    (
        "ranker_config_rollback",
        {"to_version": "v41", "expected_current": "v42"},
        "/admin/ranker/rollback",
        "/admin/ranker/reapply",
        "v42",
    ),
    (
        "service_deploy_rollback",
        {"service": "search", "to_version": "1.7", "expected_current": "1.8"},
        "/admin/deploy/rollback",
        "/admin/deploy/reapply",
        "1.8",
    ),
    (
        "price_promo_restore",
        {"price_list_id": "PL-1", "expected_current": "PL-2"},
        "/admin/prices/restore",
        "/admin/prices/reapply",
        None,
    ),
    (
        "price_promo_restore",
        {"promotion_schedule_id": "PS-1", "expected_current": "PS-2"},
        "/admin/prices/restore",
        "/admin/prices/reapply",
        None,
    ),
    (
        "delivery_threshold_restore",
        {"to_version": "DP-1", "expected_current": "DP-2"},
        "/admin/delivery/restore",
        "/admin/delivery/reapply",
        "DP-2",
    ),
    (
        "payment_route_switch",
        {"route": "backup", "expected_current": "primary"},
        "/admin/payment/route",
        "/admin/payment/reapply",
        "primary",
    ),
]


@pytest.mark.parametrize("action,params,fwd,back,restored", CASES)
def test_every_action_has_a_forward_and_an_undo_route_with_values_swapped(action, params, fwd, back, restored):
    s = step(action, **params)
    assert shop_actions.forward(s) == (fwd, params)
    path, body = shop_actions.undo(s)
    assert path == back
    swapped = {k: v for k, v in body.items() if k not in ("expected_current",)}
    assert body["expected_current"] in params.values() or body["expected_current"] is None
    assert params["expected_current"] in swapped.values()


def test_promo_code_undo_restores_the_old_end_date():
    s = step("price_promo_restore", promo_code="SPRING", promo_code_end=None, expected_current="2026-01-01T00:00:00+00:00")
    path, body = shop_actions.undo(s)
    assert (
        path == "/admin/prices/reapply"
        and body["promo_code_end"] == "2026-01-01T00:00:00+00:00"
        and body["expected_current"] is None
    )


def test_inventory_resync_is_undone_by_its_change_id():
    s = step("inventory_feed_resync", categories=["home"])
    assert shop_actions.forward(s)[0] == "/admin/inventory/resync"
    assert shop_actions.undo(s, "CH-9") == ("/admin/inventory/reapply", {"change_id": "CH-9"})
    with pytest.raises(shop_actions.UnsupportedStep):
        shop_actions.undo(s)


def test_unmappable_steps_are_rejected_before_anything_is_sent():
    with pytest.raises(shop_actions.UnsupportedStep):
        shop_actions.forward(step("format_disk"))
    with pytest.raises(shop_actions.UnsupportedStep, match="missing"):
        shop_actions.forward(step("ranker_config_rollback", to_version="v1"))
    with pytest.raises(shop_actions.UnsupportedStep, match="exactly one"):
        shop_actions.forward(step("price_promo_restore", expected_current="x"))


def test_a_plan_the_executor_cannot_run_is_never_recorded(tmp_path):
    bad = propose(
        report(), get_spec(), fingerprint={"a": "b"}, verified_active={"ranking": True},
        targets={"ranking": {"target": "t", "params": {"expected_current": "v42"}}},
    )  # fmt: skip
    rem = Remediator(AuditLog(tmp_path / "a.db"), ShopTarget("http://127.0.0.1"), dict)
    with pytest.raises(shop_actions.UnsupportedStep):
        rem.record_proposal(bad)
