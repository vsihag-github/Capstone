"""The admin API: idempotent, guarded by expected_current, authored by the approver, and logged (plan step 2, "done when")."""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from rca.shop import admin
from rca.shop.world import PROMO_CODE, World


@pytest.fixture
def client(world):
    app = FastAPI()
    app.include_router(admin.router)
    app.state.world = world
    return TestClient(app)


@dataclass
class Case:
    name: str
    undo_path: str
    redo_path: str
    break_it: Callable[[World], None]  # put the shop in the state the fix is for
    undo_body: Callable[[World], dict]  # what the executor sends to fix it (built after break_it)
    redo_body: Callable[[World], dict]  # what it sends to undo the fix (built after the fix)
    state: Callable[[World], Any]
    change_type: str
    fixed: Any
    stale: dict = field(default_factory=dict)  # a different expected_current


EXPIRED_AT = "2026-01-01T00:00:00+00:00"  # the fake clock's start: the code is expired from the moment the test begins


def expire_code(world):
    world.promo_code_set_end(PROMO_CODE, world.clock.now())


CASES = [
    Case(
        "ranker",
        "/admin/ranker/rollback",
        "/admin/ranker/reapply",
        lambda w: w.ranker_new_version({"popularity_weight": 2.0}, None, "operator", "boost", True),
        lambda w: {"to_version": "v41", "expected_current": "v42"},
        lambda w: {"to_version": "v42", "expected_current": "v41"},
        lambda w: w.ranker_version_of(),
        "ranker_config",
        "v41",
        {"expected_current": "v7"},
    ),
    Case(
        "deploy",
        "/admin/deploy/rollback",
        "/admin/deploy/reapply",
        lambda w: w.deploy("search", "1.8.3", 5.0, "operator", "deploy", True),
        lambda w: {"service": "search", "to_version": "1.7.2", "expected_current": "1.8.3"},
        lambda w: {"service": "search", "to_version": "1.8.3", "expected_current": "1.7.2"},
        lambda w: w.service_version("search"),
        "deploy",
        "1.7.2",
        {"expected_current": "1.0.0"},
    ),
    Case(
        "price list",
        "/admin/prices/restore",
        "/admin/prices/reapply",
        lambda w: w.price_push({"electronics": 1.3}, "operator", "push", True),
        lambda w: {"price_list_id": "PL-0001", "expected_current": "PL-0002"},
        lambda w: {"price_list_id": "PL-0002", "expected_current": "PL-0001"},
        lambda w: w.price_list_id,
        "price_list",
        "PL-0001",
        {"expected_current": "PL-0099"},
    ),
    Case(
        "promotion schedule",
        "/admin/prices/restore",
        "/admin/prices/reapply",
        lambda w: w.promotions_reduce(0.0, ["home"], "t", "operator", "ended", True),
        lambda w: {"promotion_schedule_id": "PS-0001", "expected_current": "PS-0002"},
        lambda w: {"promotion_schedule_id": "PS-0002", "expected_current": "PS-0001"},
        lambda w: w.schedule_id,
        "promotion",
        "PS-0001",
        {"expected_current": "PS-0099"},
    ),
    Case(
        "expired promo code",
        "/admin/prices/restore",
        "/admin/prices/reapply",
        expire_code,
        lambda w: {"promo_code": PROMO_CODE, "promo_code_end": None, "expected_current": w.promo_code()["end"]},
        lambda w: {"promo_code": PROMO_CODE, "promo_code_end": EXPIRED_AT, "expected_current": None},
        lambda w: w.promo_code()["end"],
        "promotion",
        None,
        {"expected_current": "2020-01-01T00:00:00+00:00"},
    ),
    Case(
        "delivery policy",
        "/admin/delivery/restore",
        "/admin/delivery/reapply",
        lambda w: w.delivery_new(150, 4, "operator", "policy", True),
        lambda w: {"to_version": "DP-0001", "expected_current": "DP-0002"},
        lambda w: {"to_version": "DP-0002", "expected_current": "DP-0001"},
        lambda w: w.delivery_id,
        "shipping_policy",
        "DP-0001",
        {"expected_current": "DP-0009"},
    ),
    Case(
        "payment route",
        "/admin/payment/route",
        "/admin/payment/reapply",
        lambda w: w.payment_set_failure("primary", 0.3),
        lambda w: {"route": "backup", "expected_current": "primary"},
        lambda w: {"route": "primary", "expected_current": "backup"},
        lambda w: w.active_route,
        "admin_action",
        "backup",
        {"expected_current": "backup"},
    ),
]
IDS = [case.name for case in CASES]


def post(client, path, body, key="key-1", approver="Asha"):
    headers = {"Idempotency-Key": key} if key else {}
    return client.post(path, json={**body, **({"approver": approver} if approver else {})}, headers=headers)


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_a_fix_changes_the_state_and_logs_a_row_by_the_approver(client, world, case):
    case.break_it(world)
    rows_before = len(world.telemetry.changes())
    response = post(client, case.undo_path, case.undo_body(world))
    assert response.status_code == 200 and response.json()["status"] == "applied"
    assert case.state(world) == case.fixed
    change = world.telemetry.change(response.json()["change_id"])
    assert change.type == case.change_type and change.author == "remediation:Asha" and "Asha" in change.note
    assert len(world.telemetry.changes()) == rows_before + 1


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_repeating_a_key_returns_the_stored_answer_and_changes_nothing(client, world, case):
    case.break_it(world)
    body = case.undo_body(world)
    first = post(client, case.undo_path, body)
    rows = len(world.telemetry.changes())
    again = post(client, case.undo_path, body)
    assert again.status_code == 200 and again.json() == first.json()
    assert len(world.telemetry.changes()) == rows  # the change was not applied twice


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_a_stale_plan_is_refused_with_both_values(client, world, case):
    case.break_it(world)
    before = world.snapshot()
    response = post(client, case.undo_path, {**case.undo_body(world), **case.stale}, key="key-stale")
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert (
        detail["expected"] == case.stale["expected_current"] and "current" in detail and detail["current"] != detail["expected"]
    )
    assert world.snapshot() == before  # nothing changed


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_a_missing_key_or_approver_is_refused(client, world, case):
    case.break_it(world)
    body = case.undo_body(world)
    assert post(client, case.undo_path, body, key=None).status_code == 400
    assert post(client, case.undo_path, body, approver=None).status_code == 422
    assert case.state(world) != case.fixed


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_a_key_used_for_a_different_request_is_refused(client, world, case):
    case.break_it(world)
    post(client, case.undo_path, case.undo_body(world), key="shared")
    other = post(client, case.undo_path, case.redo_body(world), key="shared")
    assert other.status_code == 422 and "different request" in other.json()["detail"]["error"]


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_the_undo_applies_the_value_that_was_just_replaced(client, world, case):
    case.break_it(world)
    broken = case.state(world)
    post(client, case.undo_path, case.undo_body(world), key="fix")
    assert case.state(world) == case.fixed
    response = post(client, case.redo_path, case.redo_body(world), key="undo")
    assert response.status_code == 200 and case.state(world) == broken


def test_a_refused_plan_can_be_retried_with_the_same_key_once_the_state_matches(client, world):
    world.ranker_new_version({"popularity_weight": 2.0}, None, "operator", "boost", True)
    stale = {"to_version": "v41", "expected_current": "v7"}
    assert post(client, "/admin/ranker/rollback", stale, key="retry").status_code == 409
    fixed = {"to_version": "v41", "expected_current": "v42"}
    assert post(client, "/admin/ranker/rollback", fixed, key="retry").status_code == 200  # the 409 was not stored


def test_an_unknown_target_is_refused_not_a_server_error(client, world):
    for path, body in (
        ("/admin/ranker/rollback", {"to_version": "v999", "expected_current": "v41"}),
        ("/admin/deploy/rollback", {"service": "search", "to_version": "9.9.9", "expected_current": "1.7.2"}),
        ("/admin/prices/restore", {"price_list_id": "PL-9999", "expected_current": "PL-0001"}),
        ("/admin/delivery/restore", {"to_version": "DP-9999", "expected_current": "DP-0001"}),
        ("/admin/payment/route", {"route": "tertiary", "expected_current": "primary"}),
    ):
        response = post(client, path, body, key=path)
        assert response.status_code == 422, path


def test_the_prices_route_needs_exactly_one_target(client):
    assert post(client, "/admin/prices/restore", {"expected_current": "PL-0001"}).status_code == 422
    both = {"price_list_id": "PL-0001", "promotion_schedule_id": "PS-0001", "expected_current": "PL-0001"}
    assert post(client, "/admin/prices/restore", both).status_code == 422


@pytest.mark.parametrize("name", ["A", "x" * 61, "   "])
def test_an_approver_name_must_have_two_to_sixty_characters(client, name):
    body = {"to_version": "v41", "expected_current": "v41"}
    assert post(client, "/admin/ranker/rollback", body, approver=name).status_code == 422


def test_a_ranker_rollback_can_name_the_categories(client, world):
    world.ranker_new_version({"popularity_weight": 2.0}, ["home"], "operator", "home only", True)
    response = post(client, "/admin/ranker/rollback", {"to_version": "v41", "expected_current": "v42", "categories": ["home"]})
    assert response.status_code == 200 and world.ranker_version_of() == "v41"
    assert post(client, "/admin/ranker/rollback", {"to_version": "v41", "categories": ["garden"]}, key="k2").status_code == 422


# ---------------------------------------------------------------------------------------------------------- the inventory resync
def test_a_resync_needs_no_expected_current_and_is_safe_to_repeat(client, world):
    baseline = world.unavailable.copy()
    world.feed_fail(["apparel"], 0.45, "t", "operator", "fail")
    first = post(client, "/admin/inventory/resync", {"categories": ["apparel"]}, key="a")
    second = post(
        client, "/admin/inventory/resync", {"categories": ["apparel"]}, key="b"
    )  # a new key: runs again, changes nothing
    assert first.status_code == second.status_code == 200 and (world.unavailable == baseline).all()
    assert [c.type for c in world.telemetry.changes()] == ["feed_sync"] * 3 and world.telemetry.change(
        first.json()["change_id"]
    ).author == "remediation:Asha"


def test_a_resync_can_be_undone(client, world):
    world.feed_fail(["apparel"], 0.45, "t", "operator", "fail")
    broken = world.unavailable.copy()
    resync = post(client, "/admin/inventory/resync", {"categories": ["apparel"]}, key="fix")
    assert (world.unavailable != broken).any()
    undo = post(client, "/admin/inventory/reapply", {"change_id": resync.json()["change_id"]}, key="undo")
    assert undo.status_code == 200 and (world.unavailable == broken).all()
    assert post(client, "/admin/inventory/reapply", {"change_id": "CHG-999999"}, key="bad").status_code == 422


def test_a_resync_for_an_unknown_category_is_refused(client):
    assert post(client, "/admin/inventory/resync", {"categories": ["garden"]}).status_code == 422
    assert post(client, "/admin/inventory/resync", {}).status_code == 422
