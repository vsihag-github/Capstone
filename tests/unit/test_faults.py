"""The fault knobs: each changes the shop as a real change would, logs what a real team would, and a reset undoes it (step 2)."""

from datetime import timedelta

import pytest

from rca.core.constants import CATEGORIES
from rca.shop.world import PRIMARY, PROMO_CODE
from rca.simulator import faults
from rca.simulator.faults import NotRecoverable, plan_fault


def log(world):
    return world.telemetry.changes()


def test_ranker_weights_change_the_settings_and_log_what_changed(world):
    applied = faults.ranker_weights(world, {"popularity_weight": 2.0, "title_match_weight": 0.3}, None)
    assert world.settings_for("toys")["popularity_weight"] == 2.0 and world.settings_for("home")["title_match_weight"] == 0.3
    (change,) = log(world)
    assert change.type == "ranker_config" and change.author == "search-relevance" and "popularity_weight" in change.note
    assert applied.undo["previous"] == dict.fromkeys(CATEGORIES, "v41")


def test_an_inventory_failure_marks_items_unavailable_in_the_named_category(world):
    faults.inventory_oos(world, 0.45, ["apparel"], "t")
    assert world.unavailable_share("apparel") == pytest.approx(0.45, abs=0.01)
    (change,) = log(world)
    assert change.type == "feed_sync" and "apparel" in change.note and change.author == "feed-service"


def test_a_campaign_records_the_mix_with_the_shares_asked_for(world):
    faults.traffic_campaign(world, 0.55, 0.50)
    mix = world.traffic_mix
    assert mix["query"]["tail"] == pytest.approx(0.55) and mix["device"]["android"] == pytest.approx(0.50)
    assert sum(mix["query"].values()) == pytest.approx(1) and sum(mix["device"].values()) == pytest.approx(1)
    assert [c.type for c in log(world)] == ["campaign"]


def test_a_price_push_and_the_end_of_promotions(world):
    applied = faults.price_push(world, 1.3, ["electronics"])
    assert world.price_multiplier["electronics"] == 1.3 and world.price_multiplier["toys"] == 1.0
    assert applied.undo["previous_price_list"] == "PL-0001"
    covered = int((world.promo_discount > 0).sum())
    ended = faults.promotions_end(world, 0.0, ["home"], "t")
    assert int((world.promo_discount > 0).sum()) < covered and ended.undo["previous_schedule"] == "PS-0001"
    assert [c.type for c in log(world)] == ["price_list", "promotion"]


def test_an_expiring_promo_code_changes_the_shop_without_a_log_entry(world):
    faults.promo_code_expiry(world, 0.20, 0.5)
    assert world.promo_code_expired() and world.promo_code()["leave_share"] == 0.5
    assert log(world) == []


def test_a_slow_deploy_is_logged_with_its_version(world):
    faults.latency_deploy(world, 5.0, "v1.8.3")
    assert world.latency_factor("search") == 5.0 and world.service_version("search") == "1.8.3"
    (change,) = log(world)
    assert change.type == "deploy" and change.note == "Search service v1.8.3 deployed" and change.author == "ci-pipeline"


def test_a_slowdown_with_no_deploy_is_silent_and_recoverable(world):
    applied = faults.latency_degrade(world, 4.0)
    assert world.latency_factor("search") == 4.0 and log(world) == []
    faults.recover(world, applied)
    assert world.latency_factor("search") == 1.0


def test_a_reset_restores_a_silent_slowdown_too(world):
    faults.latency_degrade(world, 4.0)
    world.reset()
    assert world.latency_factor("search") == 1.0 and world.snapshot() == world.baseline()


def test_a_delivery_policy_change_is_logged(world):
    faults.delivery_policy(world, 150, 4)
    assert world.delivery_fee(100) == 4
    assert [c.type for c in log(world)] == ["shipping_policy"]


def test_a_failing_payment_route_is_silent(world):
    faults.payment_failure(world, 0.30)
    assert world.payment_failure[PRIMARY] == 0.30 and log(world) == []
    world.reset()
    assert world.payment_failure[PRIMARY] == 0.05


def test_a_broken_app_release_slows_one_device_and_is_logged_as_a_release(world):
    faults.device_break(world, "ios", "add_to_cart", 0.4)
    assert world.device_factors["ios"] == (1.0, 0.4)
    (change,) = log(world)
    assert change.type == "app_release" and change.target == "ios-app"


def test_a_fault_that_ends_only_by_a_fix_cannot_be_recovered_by_time(world):
    applied = faults.ranker_weights(world, {"popularity_weight": 2.0}, None)
    with pytest.raises(NotRecoverable):
        faults.recover(world, applied)


def test_data_gaps_are_registered_as_quirks(world, fake_clock):
    now = fake_clock.now()
    faults.data_gap(world, now, now + timedelta(hours=4))
    faults.change_log_gap(world, now, now + timedelta(hours=1))
    assert {q[0] for q in world.telemetry.quirks()} == {"inventory_snapshot_gap", "change_log_empty_window"}


@pytest.fixture(scope="module")
def checklist_faults():
    from rca.core.spec import load_spec

    spec = load_spec()
    return [(i.id, f) for i in spec.checklist.incident for f in i.faults]


def test_every_fault_in_the_checklist_has_a_plan_that_runs_and_is_described(world, checklist_faults):
    for label, fault in checklist_faults:
        steps = plan_fault(world, fault, label)
        assert steps and all(step.describe and step.run for step in steps), label
        for step in steps:
            applied = step.run(world)
            assert applied.knob and isinstance(applied.undo, dict), label
        world.reset()
        assert world.snapshot() == world.baseline(), label


def test_a_plan_describes_what_it_will_do_in_plain_words(world, checklist_faults):
    text = " ".join(step.describe for label, fault in checklist_faults for step in plan_fault(world, fault, label))
    assert "Ranker config" in text and "Inventory feed" in text and "Primary payment route" in text and PROMO_CODE in text
