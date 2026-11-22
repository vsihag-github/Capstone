"""The attribution estimator on hand-made footprints: exact arithmetic, same-stage groups, honest gaps (T8)."""

import math

import pytest

from rca.agent.attribution import (
    DETERMINED,
    NO_FOOTPRINT,
    NOT_DETERMINED,
    UNAVAILABLE,
    Footprint,
    attribute,
    footprint_from_evidence,
    shapley,
)
from rca.core.spec import load_spec
from rca.tools import Evidence
from rca.tools.base import Status

SPEC = load_spec()
BASE = {"click": 0.6, "add_to_cart": 0.2, "checkout_start": 0.5, "checkout_completion": 0.8}


def fp(mix=None, **ratio) -> Footprint:
    now = {s: BASE[s] * ratio.get(s, 1.0) for s in BASE}
    return Footprint(now, dict(BASE), {}, mix)


def test_shapley_of_two_factors_matches_the_closed_form_and_sums_to_the_whole_loss():
    a, b = 0.8, 0.9
    phi = shapley({"A": a, "B": b})
    assert phi["A"] == pytest.approx((1 - a) * (1 + b) / 2) and phi["B"] == pytest.approx((1 - b) * (1 + a) / 2)
    assert sum(phi.values()) == pytest.approx(1 - a * b)


def test_two_causes_at_different_stages_split_by_their_stage_losses():
    result = attribute(SPEC, ["ranking", "payment_failure"], fp(click=0.6, checkout_completion=0.9))
    assert result.status == DETERMINED
    a, b = 0.6, 0.9
    expected = (1 - a) * (1 + b) / ((1 - a) * (1 + b) + (1 - b) * (1 + a))
    assert result.shares["ranking"] == pytest.approx(expected)
    assert sum(result.shares.values()) == pytest.approx(1.0) and result.unexplained_share == 0
    assert result.total_loss == pytest.approx(1 - a * b) and result.dominant == "ranking"


def test_a_single_cause_owns_all_of_the_loss_it_explains():
    result = attribute(SPEC, ["delivery_fee"], fp(checkout_start=0.7))
    assert result.shares["delivery_fee"] == pytest.approx(1.0)


def test_same_stage_causes_are_not_determined_but_their_group_share_is_reported():
    result = attribute(SPEC, ["ranking", "latency", "payment_failure"], fp(click=0.7, checkout_completion=0.9))
    assert result.status == NOT_DETERMINED
    assert result.shares["ranking"] is None and result.shares["latency"] is None
    assert result.cause_status["ranking"] == result.cause_status["latency"] == NOT_DETERMINED
    assert result.cause_status["payment_failure"] == DETERMINED and result.shares["payment_failure"] is not None
    ((members, group_share),) = result.groups
    assert members == ("latency", "ranking") and group_share + result.shares["payment_failure"] == pytest.approx(1.0)


def test_a_multi_stage_cause_steps_aside_at_a_stage_a_single_stage_cause_owns():
    # price_promo (add_to_cart, checkout_completion) with payment_failure (checkout_completion): the loss at add_to_cart is the
    # price push's, the loss at checkout completion is the payment route's, and both shares are determined
    result = attribute(SPEC, ["price_promo", "payment_failure"], fp(add_to_cart=0.7, checkout_completion=0.8))
    assert result.status == DETERMINED and result.shares["price_promo"] > 0 and result.shares["payment_failure"] > 0
    # but with nothing at add_to_cart there is no other stage to step to: the two share the completion stage
    shared = attribute(SPEC, ["price_promo", "payment_failure"], fp(checkout_completion=0.8))
    assert shared.status == NOT_DETERMINED and shared.shares["price_promo"] is None


def test_loss_no_cause_owns_is_unexplained_not_given_to_a_cause():
    result = attribute(SPEC, ["ranking"], fp(click=0.8, checkout_start=0.8))
    assert result.unexplained_share > 0 and result.shares["ranking"] + result.unexplained_share == pytest.approx(1.0)
    assert result.dominant is None or result.shares["ranking"] >= result.unexplained_share


def test_traffic_mix_takes_its_share_of_the_front_loss_first():
    result = attribute(SPEC, ["traffic_mix", "payment_failure"], fp(mix=0.5, click=0.8, add_to_cart=0.9, checkout_completion=0.9))
    front = -math.log(0.8) - math.log(0.9)
    assert result.stage_loss["click"] == pytest.approx(-math.log(0.8) * 0.5)
    assert result.shares["traffic_mix"] > 0 and result.shares["payment_failure"] > 0
    assert result.unexplained_share > 0  # the non-mix half of the front loss has no established owner
    assert result.shares["traffic_mix"] + result.shares["payment_failure"] + result.unexplained_share == pytest.approx(1.0)
    only_rate = attribute(
        SPEC, ["traffic_mix", "payment_failure"], fp(mix=0.0, click=0.8, add_to_cart=0.9, checkout_completion=0.9)
    )
    assert only_rate.shares["traffic_mix"] == pytest.approx(0.0) and front > 0


def test_a_cause_without_footprint_or_without_a_mix_answer_gets_no_number():
    none = attribute(SPEC, ["ranking", "payment_failure"], fp(checkout_completion=0.8))
    assert none.cause_status["ranking"] == NO_FOOTPRINT and none.shares["ranking"] is None
    blind = attribute(SPEC, ["traffic_mix", "payment_failure"], fp(mix=None, checkout_completion=0.8))
    assert blind.cause_status["traffic_mix"] == UNAVAILABLE and blind.shares["traffic_mix"] is None


def test_no_footprint_or_no_loss_is_unavailable_never_a_split():
    assert attribute(SPEC, ["ranking"], None).status == UNAVAILABLE
    assert attribute(SPEC, ["ranking"], fp()).status == UNAVAILABLE


def test_the_footprint_reads_tool_numbers_and_ignores_a_tool_that_gave_no_answer():
    numbers = {}
    for key, base in (
        ("click_share", 0.6),
        ("cart_per_click", 0.2),
        ("checkout_start_rate", 0.5),
        ("checkout_completion_rate", 0.8),
    ):
        numbers[key], numbers[f"{key}_base"] = base * 0.9, base
    funnel = Evidence(tool="funnel_compare", args={}, as_of="x", status=Status.OK, summary="x", numbers=numbers)
    mix = Evidence(tool="mix_vs_rate", args={}, as_of="x", status=Status.OK, summary="x", numbers={"mix_share_pct": 40.0})
    got = footprint_from_evidence(funnel, mix)
    assert got.mix_share == pytest.approx(0.4) and got.rates_now["click"] == pytest.approx(0.54)
    failed = funnel.model_copy(update={"status": Status.NO_DATA})
    assert footprint_from_evidence(failed, mix) is None and footprint_from_evidence(None) is None
