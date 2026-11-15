"""The shop's state: the baseline, and every way it changes, each writing a change-log row (plan step 2)."""

from datetime import timedelta

import numpy as np
import pytest

from rca.core.constants import CATEGORIES, DEVICES
from rca.shop.world import BACKUP, PRIMARY, PROMO_CODE, World, WorldError, previous_version
from rca.telemetry.changelog import QUIRK_CHANGE_LOG_EMPTY


def types(world):
    return [c.type for c in world.telemetry.changes()]


# ---------------------------------------------------------------------------------------------------------------- the baseline
def test_the_baseline_has_41_ranker_versions_and_v41_is_current_everywhere(world):
    assert len(world.ranker_settings) == 41
    assert set(world.ranker_current.values()) == {"v41"}
    assert world.settings_for("home") == world.spec.ranker.normal()


def test_ranker_versions_are_published_for_config_diff(world):
    assert world.telemetry.config_version("v41") == world.spec.ranker.normal()
    assert world.telemetry.config_version("v1")["popularity_weight"] == 0.25


def test_the_history_starts_seven_days_before_the_shop_was_made(world, fake_clock):
    assert world.history_start == fake_clock.now() - timedelta(days=7)


def test_services_start_at_the_versions_in_the_background_deploys(world):
    assert world.service_version("search") == "1.7.2" and world.service_version("recommendations") == "2.3.0"
    assert all(world.latency_factor(s) == 1.0 for s in world.services)


def test_the_baseline_policy_prices_and_payment(world):
    assert (world.delivery_threshold, world.delivery_fee_amount) == (50, 4)
    assert world.payment_failure == {PRIMARY: 0.05, BACKUP: 0.05} and world.active_route == PRIMARY
    assert world.promo_code()["end"] is None and not world.promo_code_expired()
    assert world.device_factors == dict.fromkeys(DEVICES, (1.0, 1.0)) and world.traffic_mix is None


def test_about_five_percent_of_items_start_unavailable(world):
    for category in CATEGORIES:
        assert world.unavailable_share(category) == pytest.approx(0.05, abs=0.03)


def test_the_delivery_fee_is_zero_at_or_above_the_threshold(world):
    assert world.delivery_fee(49.99) == 4 and world.delivery_fee(50) == 0 and world.delivery_fee(120) == 0


def test_a_price_is_the_base_price_times_the_multiplier_times_one_minus_the_discount(world):
    promoted = int(np.flatnonzero(world.promo_discount > 0)[0])
    plain = int(np.flatnonzero(world.promo_discount == 0)[0])
    assert world.price(plain) == pytest.approx(world.catalog.base_price[plain], abs=0.01)
    assert world.price(promoted) == pytest.approx(
        world.catalog.base_price[promoted] * (1 - world.promo_discount[promoted]), abs=0.01
    )


def test_previous_version_steps_back_one_patch_or_minor():
    assert previous_version("1.7.2") == "1.7.1" and previous_version("2.3.0") == "2.2.9" and previous_version("1.0.0") == "0.9.9"


# ------------------------------------------------------------------------------------------------------------------ the ranker
def test_a_new_ranker_version_changes_only_what_it_says_and_is_logged(world):
    version, change_id = world.ranker_new_version({"popularity_weight": 2.0}, None, "operator", "popularity boost raised", True)
    assert version == "v42" and world.ranker_version_of() == "v42"
    assert world.settings_for("toys")["popularity_weight"] == 2.0 and world.settings_for("toys")["title_match_weight"] == 1.0
    change = world.telemetry.change(change_id)
    assert (change.type, change.from_value, change.to_value, change.author) == ("ranker_config", "v41", "v42", "operator")
    assert world.telemetry.config_version("v42")["popularity_weight"] == 2.0


def test_a_ranker_version_for_some_categories_leaves_the_others(world):
    world.ranker_new_version({"popularity_weight": 2.0}, ["home"], "operator", "home only")
    assert world.ranker_current["home"] == "v42" and world.ranker_current["toys"] == "v41"
    assert world.ranker_version_of() == "mixed"


def test_activating_an_old_version_rolls_back_and_is_logged(world):
    world.ranker_new_version({"popularity_weight": 2.0}, None, "operator", "boost")
    change_id = world.ranker_activate("v41", None, "remediation:Asha", "rollback")
    assert world.ranker_version_of() == "v41" and world.telemetry.change(change_id).author == "remediation:Asha"
    with pytest.raises(WorldError, match="unknown ranker version"):
        world.ranker_activate("v999", None, "x", "x")


# --------------------------------------------------------------------------------------------------------------- availability
def test_a_feed_failure_raises_unavailability_in_the_named_category_only(world):
    before = {c: world.unavailable_share(c) for c in CATEGORIES}
    world.feed_fail(["apparel"], 0.45, "t1", "operator", "feed sync failed")
    assert world.unavailable_share("apparel") == pytest.approx(0.45, abs=0.01)
    assert all(world.unavailable_share(c) == before[c] for c in CATEGORIES if c != "apparel")
    assert "feed_sync" in types(world)


def test_the_same_feed_failure_marks_the_same_items(world):
    world.feed_fail(["apparel"], 0.45, "t1", "operator", "fail")
    first = world.unavailable.copy()
    world.reset()
    world.feed_fail(["apparel"], 0.45, "t1", "operator", "fail")
    assert (world.unavailable == first).all()


def test_a_resync_restores_what_the_warehouse_has(world):
    baseline = world.unavailable.copy()
    world.feed_fail(["apparel", "toys"], 0.5, "t1", "operator", "fail")
    change_id = world.feed_resync(["apparel", "toys"], "remediation:Asha", "resync")
    assert (world.unavailable == baseline).all() and world.telemetry.change(change_id).type == "feed_sync"


def test_a_resync_is_safe_to_repeat(world):
    world.feed_fail(["apparel"], 0.5, "t1", "operator", "fail")
    world.feed_resync(["apparel"], "remediation:Asha", "resync")
    once = world.unavailable.copy()
    world.feed_resync(["apparel"], "remediation:Asha", "resync")
    assert (world.unavailable == once).all()


def test_a_change_log_quirk_hides_the_fault_entry_but_not_an_admin_one(world, fake_clock):
    world.telemetry.add_quirk(
        QUIRK_CHANGE_LOG_EMPTY, fake_clock.now() - timedelta(hours=6), fake_clock.now() + timedelta(minutes=40)
    )
    assert world.feed_fail(["apparel"], 0.45, "t1", "operator", "fail", from_fault=True) is None
    assert types(world) == []
    assert world.feed_resync(["apparel"], "remediation:Asha", "resync") is not None and types(world) == ["feed_sync"]


# --------------------------------------------------------------------------------------------------------------------- services
def test_a_deploy_sets_the_latency_factor_and_a_rollback_undoes_it(world):
    world.deploy("search", "1.8.3", 5.0, "operator", "Search service 1.8.3 deployed", True)
    assert world.latency_factor("search") == 5.0 and world.service_version("search") == "1.8.3"
    change_id = world.service_activate("search", "1.7.2", "remediation:Asha", "rollback")
    assert world.latency_factor("search") == 1.0 and world.telemetry.change(change_id).to_value == "1.7.2"
    with pytest.raises(WorldError, match="never had version"):
        world.service_activate("search", "9.9.9", "x", "x")


# ------------------------------------------------------------------------------------------------------------ prices, promotions
def test_a_price_push_multiplies_prices_in_the_named_categories_only(world):
    electronics = int(np.flatnonzero(np.array(world.catalog.product_category) == "electronics")[0])
    toys = int(np.flatnonzero(np.array(world.catalog.product_category) == "toys")[0])
    before = world.price(electronics), world.price(toys)
    world.price_push({"electronics": 1.3}, "operator", "Price list update", True)
    assert world.price(electronics) == pytest.approx(before[0] * 1.3, abs=0.02) and world.price(toys) == before[1]
    assert world.price_list_id == "PL-0002"


def test_ending_promotions_removes_discounts_in_those_categories(world):
    covered = lambda cat: int(((world.promo_discount > 0) & (np.array(world.catalog.product_category) == cat)).sum())  # noqa: E731
    before = covered("home"), covered("toys")
    world.promotions_reduce(0.0, ["home"], "t1", "operator", "Promotion schedule updated")
    assert covered("home") == 0 and covered("toys") == before[1] and before[0] > 0


def test_restoring_the_price_list_restores_the_prices(world):
    row = int(np.flatnonzero(np.array(world.catalog.product_category) == "electronics")[0])
    before = world.price(row)
    world.price_push({"electronics": 1.3}, "operator", "push")
    world.price_restore("PL-0001", None, "remediation:Asha", "restore")
    assert world.price(row) == before
    with pytest.raises(WorldError, match="unknown price list"):
        world.price_restore("PL-9999", None, "x", "x")


def test_restoring_a_promotion_schedule_brings_the_promotions_back(world):
    covered = int((world.promo_discount > 0).sum())
    world.promotions_reduce(0.0, list(CATEGORIES), "t1", "operator", "ended")
    assert int((world.promo_discount > 0).sum()) == 0
    world.price_restore(None, "PS-0001", "remediation:Asha", "restore")
    assert int((world.promo_discount > 0).sum()) == covered


def test_an_expiring_promo_code_is_not_a_logged_change_but_an_extension_is(world, fake_clock):
    world.promo_code_set_end(PROMO_CODE, fake_clock.now())
    assert world.promo_code_expired() and types(world) == []
    change_id = world.promo_code_set_end(PROMO_CODE, None, "remediation:Asha", "extend the code")
    assert not world.promo_code_expired() and world.telemetry.change(change_id).type == "promotion"


# --------------------------------------------------------------------------------------------------- delivery, payment, traffic
def test_a_new_delivery_policy_is_logged_and_can_be_restored(world):
    world.delivery_new(150, 4, "operator", "Shipping policy update", True)
    assert world.delivery_fee(100) == 4 and world.delivery_id == "DP-0002"
    change = world.telemetry.changes(["shipping_policy"])[0]
    assert "free over 150" in change.to_value and change.from_value == "DP-0001"
    world.delivery_activate("DP-0001", "remediation:Asha", "restore")
    assert world.delivery_fee(100) == 0
    with pytest.raises(WorldError, match="unknown delivery policy"):
        world.delivery_activate("DP-9999", "x", "x")


def test_a_failing_payment_route_is_not_a_shop_change_and_a_switch_is(world):
    world.payment_set_failure(PRIMARY, 0.30)
    assert world.payment_failure_probability() == 0.30 and types(world) == []
    world.payment_switch(BACKUP, "remediation:Asha", "switch to the backup route")
    assert world.payment_failure_probability() == 0.05 and types(world) == ["admin_action"]
    with pytest.raises(WorldError, match="unknown payment route"):
        world.payment_switch("tertiary", "x", "x")


def test_a_campaign_records_the_traffic_mix_for_the_simulator(world):
    world.campaign_start({"query": {"tail": 0.55}}, "operator", "Campaign started", True)
    assert world.traffic_mix == {"query": {"tail": 0.55}} and types(world) == ["campaign"]


def test_a_device_factor_can_be_lowered_for_one_device(world):
    world.device_factor_set("ios", cart_factor=0.4)
    assert world.device_factors["ios"] == (1.0, 0.4) and world.device_factors["web"] == (1.0, 1.0)


# ------------------------------------------------------------------------------------------------------------ reset and reopening
def test_a_reset_returns_the_state_to_the_baseline_and_keeps_the_history(world, fake_clock):
    world.ranker_new_version({"popularity_weight": 2.0}, None, "operator", "boost", True)
    world.feed_fail(["apparel"], 0.45, "t1", "operator", "fail")
    world.deploy("search", "1.8.3", 5.0, "operator", "deploy", True)
    world.price_push({"electronics": 1.3}, "operator", "push")
    world.delivery_new(150, 4, "operator", "policy")
    world.payment_set_failure(PRIMARY, 0.3)
    world.promo_code_set_end(PROMO_CODE, fake_clock.now())
    world.device_factor_set("ios", cart_factor=0.4)
    world.campaign_start({"query": {"tail": 0.55}}, "operator", "campaign")
    assert world.snapshot() != world.baseline()
    rows_before = len(world.telemetry.changes())
    world.reset()
    assert world.snapshot() == world.baseline()
    assert len(world.telemetry.changes()) == rows_before and "v42" in world.ranker_settings  # history is history


def test_a_reset_twice_is_fine(world):
    world.reset()
    world.reset()
    assert world.snapshot() == world.baseline()


def test_reopening_the_shop_keeps_its_state_and_does_not_start_again(world, tmp_path, fake_clock, small_catalog_path):
    world.ranker_new_version({"popularity_weight": 2.0}, None, "operator", "boost")
    started = world.history_start
    reopened = World(tmp_path / "data", world.spec, fake_clock, small_catalog_path)
    try:
        assert reopened.ranker_version_of() == "v42" and len(reopened.ranker_settings) == 42
        assert reopened.history_start == started and reopened.baseline() == world.baseline()
    finally:
        reopened.close()
