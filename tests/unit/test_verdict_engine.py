# ruff: noqa: E501  (parameter tables read better on one line each)
"""The verdict engine on hand-made evidence: label rules at their boundaries, the rubric, ranking and outcomes (T6)."""

import itertools
import random
from datetime import datetime, timedelta

import pytest

from rca.agent.verdict import (
    CONTRADICTS,
    NEUTRAL,
    SUPPORTS,
    UNAVAILABLE,
    Label,
    Situation,
    decide,
    grade,
    rank,
)
from rca.core.constants import (
    OUTCOME_CAUSE_UNKNOWN,
    OUTCOME_EVIDENCE_MISSING,
    OUTCOME_MULTI_CAUSE,
    OUTCOME_NO_CONFIRMED_DROP,
    OUTCOME_NOT_YET_CONFIRMABLE,
    UNAVAILABLE_REASONS,
)
from rca.core.spec import load_spec
from rca.tools import Evidence
from rca.tools.base import Status

SPEC = load_spec()
ONSET = datetime(2026, 1, 8, 12, 0)
TRIGGER = ONSET + timedelta(minutes=10)
SIT = Situation(ONSET, TRIGGER, "confirmed")
SIGNALS = {s.id: (cause, s) for cause, c in SPEC.causes.cause.items() for s in c.signals}


def ev(tool: str, numbers: dict | None = None, status: str = "ok", data: dict | None = None, window=None, **args) -> Evidence:
    return Evidence(
        tool=tool, args=args, as_of="2026-01-08T13:00:00", status=Status(status), summary="x", numbers=numbers or {},
        data=data or {}, window=window,
    )  # fmt: skip


def change(kind: str, minutes_before: float, to: str = "", target: str = "") -> dict:
    return {"type": kind, "to": to, "target": target, "minutes_before_onset": minutes_before, "time": "t", "aligned": True}


def log(*changes: dict, source: str = "available", hours: int = 6) -> Evidence:
    window = ((ONSET - timedelta(hours=hours)).isoformat(), ONSET.isoformat())
    return ev("change_log", {}, data={"source_status": source, "changes": list(changes)}, window=window)


def label_of(signal_id: str, *evidence: Evidence, situation: Situation = SIT) -> Label:
    verdict = decide(SPEC, evidence, situation)
    return next(lab for lab in verdict.labels if lab.signal == signal_id)


# ------------------------------------------------------------------------------------------------------------ label rules
FUNNEL = {
    "click_share_change_pct": 0.0, "click_share_p_value": 0.5, "cart_per_click_change_pct": 0.0,
    "checkout_start_change_pct": 0.0, "checkout_start_p_value": 0.5,
    "checkout_completion_change_pct": 0.0, "checkout_completion_p_value": 0.5,
}  # fmt: skip


def funnel(**changes: float) -> Evidence:
    return ev("funnel_compare", {**FUNNEL, **changes}, slice="all")


@pytest.mark.parametrize(
    ("signal", "changes", "expected"),
    [
        ("ranking.click_share_drop", {"click_share_change_pct": 10.0, "click_share_p_value": 0.005}, SUPPORTS),
        ("ranking.click_share_drop", {"click_share_change_pct": 9.99, "click_share_p_value": 0.005}, NEUTRAL),
        ("ranking.click_share_drop", {"click_share_change_pct": 30, "click_share_p_value": 0.01}, NEUTRAL),  # p must be below 0.01
        ("ranking.click_share_drop", {"click_share_change_pct": 30, "click_share_p_value": 0.001, "cart_per_click_change_pct": 8.01}, NEUTRAL),
        ("ranking.click_share_drop", {"click_share_change_pct": 30, "click_share_p_value": 0.001, "cart_per_click_change_pct": -8.0}, SUPPORTS),
        ("ranking.click_share_drop", {"click_share_change_pct": 4.99}, CONTRADICTS),
        ("ranking.click_share_drop", {"click_share_change_pct": 5.0}, NEUTRAL),
        ("inventory.cart_per_click_drop", {"cart_per_click_change_pct": 10.0}, SUPPORTS),
        ("inventory.cart_per_click_drop", {"cart_per_click_change_pct": 2.99}, CONTRADICTS),
        ("inventory.cart_per_click_drop", {"cart_per_click_change_pct": 3.0}, NEUTRAL),
        ("price.cart_per_click_drop", {"cart_per_click_change_pct": 12.0, "click_share_change_pct": 8.0}, SUPPORTS),
        ("price.cart_per_click_drop", {"cart_per_click_change_pct": 12.0, "click_share_change_pct": 8.5}, NEUTRAL),
        ("delivery_fee.stage_signature", {"checkout_start_change_pct": 12, "checkout_start_p_value": 0.001}, SUPPORTS),
        ("delivery_fee.stage_signature", {"checkout_start_change_pct": 12, "checkout_start_p_value": 0.001, "click_share_change_pct": 9}, NEUTRAL),
        ("delivery_fee.stage_signature", {"checkout_start_change_pct": 4.9}, CONTRADICTS),
        ("payment_failure.stage_signature", {"checkout_completion_change_pct": 11, "checkout_completion_p_value": 0.001}, SUPPORTS),
        ("payment_failure.stage_signature", {"checkout_completion_change_pct": 11, "checkout_completion_p_value": 0.001, "checkout_start_change_pct": 9}, NEUTRAL),
        ("payment_failure.stage_signature", {"checkout_completion_change_pct": 4.0}, CONTRADICTS),
    ],
)  # fmt: skip
def test_funnel_signals_at_their_thresholds(signal, changes, expected):
    assert label_of(signal, funnel(**changes)).label == expected


@pytest.mark.parametrize(
    ("numbers", "expected"),
    [
        ({"quality_change_pct": 10.0}, SUPPORTS),
        ({"quality_change_pct": 9.9}, NEUTRAL),
        ({"quality_change_pct": 2.9}, CONTRADICTS),
        ({"quality_change_pct": -2.9}, CONTRADICTS),
        ({"quality_change_pct": 3.0}, NEUTRAL),
    ],
)
def test_replay_quality(numbers, expected):
    assert label_of("ranking.replay_quality_drop", ev("replay_queries", numbers)).label == expected


@pytest.mark.parametrize(
    ("numbers", "expected"),
    [
        ({"max_setting_change_pct": 25.0, "n_settings_changed": 2}, SUPPORTS),
        ({"max_setting_change_pct": 24.9, "n_settings_changed": 2}, NEUTRAL),
        ({"max_setting_change_pct": 0.0, "n_settings_changed": 0}, CONTRADICTS),
    ],
)
def test_config_diff(numbers, expected):
    assert label_of("ranking.config_diff_material", ev("config_diff", numbers)).label == expected


def snapshot(hour: datetime, **numbers) -> Evidence:
    return ev("inventory_stats", numbers, data={"series": [{"hour": hour.isoformat(timespec="minutes")}]})


@pytest.mark.parametrize(
    ("numbers", "expected"),
    [
        ({"unavailable_rise_points": 5.0, "unavailable_ratio": 2.0}, SUPPORTS),
        ({"unavailable_rise_points": 4.9, "unavailable_ratio": 2.0}, NEUTRAL),
        ({"unavailable_rise_points": 6.0, "unavailable_ratio": 1.9}, NEUTRAL),
        ({"unavailable_rise_points": 0.9, "unavailable_ratio": 1.1}, CONTRADICTS),
        ({"unavailable_rise_points": 1.0, "unavailable_ratio": 1.1}, NEUTRAL),
    ],
)
def test_inventory_rise_with_a_snapshot_taken_after_the_trigger(numbers, expected):
    after = TRIGGER + timedelta(minutes=5)
    assert label_of("inventory.unavailable_rise", snapshot(after, **numbers)).label == expected


def test_a_snapshot_older_than_the_trigger_can_never_contradict_it_is_unavailable_not_zero():
    old = snapshot(ONSET.replace(minute=0), unavailable_rise_points=0.0, unavailable_ratio=1.0)
    lab = label_of("inventory.unavailable_rise", old)
    assert (lab.label, lab.reason) == (UNAVAILABLE, "no_data_in_window")
    rise = snapshot(ONSET.replace(minute=0), unavailable_rise_points=9.0, unavailable_ratio=3.0)  # a rise is a rise
    assert label_of("inventory.unavailable_rise", rise).label == SUPPORTS


@pytest.mark.parametrize(
    ("share", "expected"), [(15.0, SUPPORTS), (14.9, NEUTRAL), (8.0, CONTRADICTS), (8.1, NEUTRAL), (0.0, CONTRADICTS)]
)
def test_top_items(share, expected):
    assert label_of("inventory.top_items_unavailable", ev("inventory_stats", {"top_unavailable_pct": share})).label == expected


@pytest.mark.parametrize(
    ("numbers", "expected"),
    [
        ({"mix_share_pct": 60.0, "rate_share_pct": 40.0}, SUPPORTS),
        ({"mix_share_pct": 59.9, "rate_share_pct": 40.1}, NEUTRAL),
        ({"mix_share_pct": 25.0, "rate_share_pct": 75.0}, CONTRADICTS),
        ({"mix_share_pct": 25.1, "rate_share_pct": 74.9}, NEUTRAL),
    ],
)
def test_mix_share(numbers, expected):
    assert label_of("mix.mix_effect_share", ev("mix_vs_rate", numbers)).label == expected


@pytest.mark.parametrize(
    ("numbers", "expected"),
    [
        ({"max_segment_fall_pct": 7.9}, SUPPORTS),
        ({"max_segment_fall_pct": 8.0}, NEUTRAL),
        ({"max_segment_fall_pct": 15.0, "max_segment_fall_p_value": 0.001}, CONTRADICTS),
        ({"max_segment_fall_pct": 15.0, "max_segment_fall_p_value": 0.05}, NEUTRAL),
        ({"max_segment_fall_pct": 14.9, "max_segment_fall_p_value": 0.001}, NEUTRAL),
    ],
)
def test_segments_flat(numbers, expected):
    assert label_of("mix.segment_rates_flat", ev("segment_breakdown", numbers)).label == expected


def test_no_segment_large_enough_is_unavailable_not_flat():
    lab = label_of("mix.segment_rates_flat", ev("segment_breakdown", {"max_segment_share_pct": 40.0}))
    assert (lab.label, lab.reason) == (UNAVAILABLE, "insufficient_data")


@pytest.mark.parametrize(("share", "expected"), [(50.0, SUPPORTS), (50.1, NEUTRAL), (70.0, CONTRADICTS), (69.9, NEUTRAL)])
def test_drop_is_broad(share, expected):
    assert label_of("latency.drop_is_broad", ev("segment_breakdown", {"max_segment_share_pct": share})).label == expected


@pytest.mark.parametrize(
    ("numbers", "expected"),
    [
        ({"price_index_change_pct": 8.0}, SUPPORTS),
        ({"price_index_change_pct": 1.0, "promo_coverage_change_pct": 50.0}, SUPPORTS),
        ({"price_index_change_pct": 1.0, "promo_coverage_change_pct": 49.0}, NEUTRAL),
        ({"price_index_change_pct": 1.9, "promo_coverage_change_pct": 9.9}, CONTRADICTS),
        ({"price_index_change_pct": 2.0, "promo_coverage_change_pct": 0.0}, NEUTRAL),
    ],
)
def test_price_data(numbers, expected):
    assert label_of("price.change_in_data", ev("price_promo_history", numbers)).label == expected


@pytest.mark.parametrize(
    ("numbers", "expected"),
    [
        ({"p95_ratio": 1.5}, SUPPORTS),
        ({"p95_ratio": 1.2, "timeout_ratio": 3.0, "timeout_rate": 0.005}, SUPPORTS),
        ({"p95_ratio": 1.2, "timeout_ratio": 3.0, "timeout_rate": 0.004}, NEUTRAL),  # too rare to count
        ({"p95_ratio": 1.15, "timeout_ratio": 1.5, "timeout_rate": 0.0001}, CONTRADICTS),
        ({"p95_ratio": 1.15, "timeout_ratio": 1.6, "timeout_rate": 0.0001}, NEUTRAL),
        ({"p95_ratio": 1.16, "timeout_ratio": 1.0}, NEUTRAL),
    ],
)
def test_latency(numbers, expected):
    assert label_of("latency.percentiles_rise", ev("latency_stats", numbers)).label == expected


@pytest.mark.parametrize(
    ("numbers", "expected"),
    [
        ({"threshold_now": 125.0, "threshold_base": 100.0, "fee_now": 4.0, "fee_base": 4.0}, SUPPORTS),
        ({"threshold_now": 100.0, "threshold_base": 100.0, "fee_now": 5.0, "fee_base": 4.0}, SUPPORTS),
        ({"threshold_now": 124.0, "threshold_base": 100.0, "fee_now": 4.0, "fee_base": 4.0}, NEUTRAL),
        ({"threshold_now": 100.0, "threshold_base": 100.0, "fee_now": 4.0, "fee_base": 4.0}, CONTRADICTS),
    ],
)
def test_fee(numbers, expected):
    assert label_of("delivery_fee.fee_material", ev("checkout_diagnostics", numbers, kind="delivery_fee")).label == expected


@pytest.mark.parametrize(
    ("ratio", "expected"), [(2.0, SUPPORTS), (1.99, NEUTRAL), (1.2, CONTRADICTS), (0.8, CONTRADICTS), (1.21, NEUTRAL)]
)
def test_route_failure(ratio, expected):
    assert (
        label_of(
            "payment_failure.route_failure_rate", ev("checkout_diagnostics", {"route_failure_ratio": ratio}, kind="payment")
        ).label
        == expected
    )


def promo(ratio=None, ended=None, now=None, base=None, changes=()) -> Evidence:
    numbers = {
        k: v
        for k, v in {
            "promo_error_ratio": ratio,
            "code_end_minutes_before_onset": ended,
            "promo_error_pct": now,
            "promo_error_base_pct": base,
        }.items()
        if v is not None
    }
    return ev("checkout_diagnostics", numbers, data={"changes": list(changes)}, kind="promo_codes")


def test_promo_code_errors():
    assert label_of("price_promo.promo_code_errors", promo(3.0, 5.0)).label == SUPPORTS
    assert label_of("price_promo.promo_code_errors", promo(3.0, 61.0)).label == NEUTRAL  # the code ended long before the drop
    assert label_of("price_promo.promo_code_errors", promo(3.0, None)).label == NEUTRAL  # nothing says when it ended
    assert label_of("price_promo.promo_code_errors", promo(1.1, 5.0)).label == CONTRADICTS
    # errors now and none in the baseline: no finite ratio, treated as an unbounded rise, the code end from the aligned change entry
    aligned = [change("promotion", 2.0, target="promo-code:SAVE")]
    assert label_of("price_promo.promo_code_errors", promo(None, None, now=2.0, base=0.0, changes=aligned)).label == SUPPORTS
    assert label_of("price_promo.promo_code_errors", promo(None, None, now=2.0, base=0.0)).label == NEUTRAL
    lab = label_of("price_promo.promo_code_errors", promo(None, None, now=None, base=None))
    assert (lab.label, lab.reason) == (UNAVAILABLE, "insufficient_data")


# ---------------------------------------------------------------------------------------------------------- the log signals
def test_a_logged_change_inside_the_alignment_window_supports():
    assert label_of("ranking.change_in_log", log(change("ranker_config", 59.0))).label == SUPPORTS
    assert label_of("ranking.change_in_log", log(change("ranker_config", -10.0))).label == SUPPORTS  # up to 10 minutes after


def test_a_change_after_the_estimated_onset_still_counts_if_it_is_inside_the_trigger_bucket():
    """The estimated onset runs early (the detector backs up); a change 15 minutes after it, in the trigger bucket, is aligned."""
    assert label_of("ranking.change_in_log", log(change("ranker_config", -14.0))).label == SUPPORTS
    assert label_of("ranking.change_in_log", log(change("ranker_config", -16.0))).label != SUPPORTS  # after the trigger bucket
    assert (
        label_of(
            "ranking.change_in_log", log(change("ranker_config", -14.0)), situation=Situation(ONSET, None, "confirmed")
        ).label
        != SUPPORTS
    )


def test_the_other_types_do_not_count_and_no_such_change_in_six_hours_contradicts():
    assert label_of("ranking.change_in_log", log(change("deploy", 5.0))).label == CONTRADICTS
    assert label_of("ranking.change_in_log", log()).label == CONTRADICTS
    assert (
        label_of("ranking.change_in_log", log(change("ranker_config", 61.0))).label == NEUTRAL
    )  # a change, but outside the window
    assert label_of("ranking.change_in_log", log(change("ranker_config", 361.0))).label == CONTRADICTS  # older than the look-back


def test_a_log_window_shorter_than_the_lookback_cannot_contradict():
    assert label_of("ranking.change_in_log", log(hours=2)).label == NEUTRAL


def test_an_unreadable_log_is_unavailable_never_no_change():
    for item in (log(source="unavailable"), ev("change_log", {}, status="error")):
        lab = label_of("ranking.change_in_log", item)
        assert lab.label == UNAVAILABLE and lab.reason in UNAVAILABLE_REASONS
    assert label_of("ranking.change_in_log").reason == "not_run"


def test_signals_that_never_contradict_are_never_used_against_a_cause():
    assert label_of("inventory.feed_failure_logged", log()).label == NEUTRAL
    assert label_of("mix.campaign_in_log", log()).label == NEUTRAL
    assert label_of("latency.deploy_in_log", log(change("deploy", 5.0, target="recommendations"))).label == NEUTRAL
    assert label_of("latency.deploy_in_log", log(change("deploy", 5.0, target="search"))).label == SUPPORTS
    assert label_of("inventory.feed_failure_logged", log(change("feed_sync", 5.0, to="ok (5% unavailable)"))).label == NEUTRAL
    assert label_of("inventory.feed_failure_logged", log(change("feed_sync", 5.0, to="failed"))).label == SUPPORTS
    assert label_of("delivery_fee.policy_change_in_log", log()).label == CONTRADICTS  # this one can contradict


@pytest.mark.parametrize("status", ["no_data", "insufficient_data", "inconsistent", "error"])
def test_a_tool_without_an_answer_makes_its_signals_unavailable_with_a_reason(status):
    lab = label_of("latency.percentiles_rise", ev("latency_stats", {"p95_ratio": 9.0}, status=status))
    assert lab.label == UNAVAILABLE and lab.reason in UNAVAILABLE_REASONS and lab.reason != "not_run"


def test_every_signal_has_an_evaluator_and_text_signals_are_not_run():
    verdict = decide(SPEC, [], SIT)
    assert {lab.signal for lab in verdict.labels} == set(SIGNALS)
    assert all(
        lab.label == UNAVAILABLE and lab.reason == "not_run" for lab in verdict.labels
    )  # no evidence at all: nothing is zero
    assert all(lab.reason == "not_run" for lab in verdict.labels if lab.signal.startswith("text."))


# --------------------------------------------------------------------------------------------------------------- confidence
def labels_for(cause: str, **by_signal: str) -> list[Label]:
    out = []
    for signal in SPEC.causes.cause[cause].signals:
        out.append(Label(signal.id, cause, by_signal.get(signal.id, NEUTRAL), critical=signal.critical, aligned=signal.aligned))
    return out


def level(cause: str, **by_signal: str) -> str:
    return grade(SPEC, cause, labels_for(cause, **by_signal)).level


def test_the_rubric_levels():
    s = SUPPORTS
    # High: two supports, one aligned, no contradiction, the critical signal present
    assert level("ranking", **{"ranking.change_in_log": s, "ranking.config_diff_material": s}) == "High"
    # one support only: Medium, because it is critical or aligned
    assert level("ranking", **{"ranking.change_in_log": s}) == "Medium"
    # two supports but none aligned: not High (the aligned one is missing)
    assert level("ranking", **{"ranking.click_share_drop": s, "ranking.config_diff_material": s}) == "Low"
    # one unaligned and non-critical support is not enough for Medium
    assert level("inventory", **{"inventory.cart_per_click_drop": s}) == "Low"
    # a contradiction blocks High
    assert (
        level(
            "ranking",
            **{"ranking.change_in_log": s, "ranking.config_diff_material": s, "ranking.replay_quality_drop": CONTRADICTS},
        )
        == "Medium"
    )
    # a critical signal that is unavailable blocks High
    assert (
        level(
            "ranking", **{"ranking.change_in_log": UNAVAILABLE, "ranking.click_share_drop": s, "ranking.config_diff_material": s}
        )
        == "Low"
    )
    assert (
        level(
            "inventory",
            **{"inventory.unavailable_rise": UNAVAILABLE, "inventory.feed_failure_logged": s, "inventory.cart_per_click_drop": s},
        )
        == "Medium"
    )
    # a contradicted critical signal caps at Low whatever else supports it
    assert (
        level(
            "ranking", **{"ranking.change_in_log": CONTRADICTS, "ranking.click_share_drop": s, "ranking.config_diff_material": s}
        )
        == "Low"
    )


def test_unavailable_is_not_zero_and_not_a_contradiction():
    s = SUPPORTS
    with_gap = grade(
        SPEC,
        "inventory",
        labels_for("inventory", **{"inventory.feed_failure_logged": s, "inventory.top_items_unavailable": UNAVAILABLE}),
    )
    without = grade(SPEC, "inventory", labels_for("inventory", **{"inventory.feed_failure_logged": s}))
    assert (with_gap.score, with_gap.contradicts) == (without.score, without.contradicts)
    contradicted = grade(
        SPEC,
        "inventory",
        labels_for("inventory", **{"inventory.feed_failure_logged": s, "inventory.top_items_unavailable": CONTRADICTS}),
    )
    assert contradicted.score < with_gap.score
    assert "inventory.top_items_unavailable" in with_gap.unavailable


def test_a_critical_signal_that_is_unavailable_is_reported():
    verdict = grade(
        SPEC,
        "payment_failure",
        labels_for(
            "payment_failure", **{"payment_failure.stage_signature": SUPPORTS, "payment_failure.route_failure_rate": UNAVAILABLE}
        ),
    )
    assert verdict.critical_unavailable == ("payment_failure.route_failure_rate",) and verdict.level == "Medium"


def test_an_added_contradiction_never_raises_confidence():
    """Property over 3,000 random label vectors: turning any one label into a contradiction never raises the level or the score."""
    rng = random.Random(7)
    rank_of = {"Low": 1, "Medium": 2, "High": 3}
    for _ in range(3000):
        cause = rng.choice(list(SPEC.causes.cause))
        by = {s.id: rng.choice([SUPPORTS, SUPPORTS, CONTRADICTS, NEUTRAL, UNAVAILABLE]) for s in SPEC.causes.cause[cause].signals}
        before = grade(SPEC, cause, labels_for(cause, **by))
        target = rng.choice(list(by))
        after = grade(SPEC, cause, labels_for(cause, **{**by, target: CONTRADICTS}))
        assert rank_of[after.level] <= rank_of[before.level]
        assert after.score <= before.score


def test_an_added_support_never_lowers_confidence_unless_it_replaces_nothing():
    """The mirror property: turning a neutral or unavailable label into a support never lowers the level."""
    rng = random.Random(11)
    rank_of = {"Low": 1, "Medium": 2, "High": 3}
    for _ in range(3000):
        cause = rng.choice(list(SPEC.causes.cause))
        by = {s.id: rng.choice([SUPPORTS, CONTRADICTS, NEUTRAL, UNAVAILABLE]) for s in SPEC.causes.cause[cause].signals}
        free = [k for k, v in by.items() if v in (NEUTRAL, UNAVAILABLE)]
        if not free:
            continue
        before = grade(SPEC, cause, labels_for(cause, **by))
        after = grade(SPEC, cause, labels_for(cause, **{**by, rng.choice(free): SUPPORTS}))
        assert rank_of[after.level] >= rank_of[before.level]


def test_the_level_equals_the_rule_for_every_combination_of_a_small_cause():
    """Exhaustive: payment_failure has two numeric signals; the level equals the rubric for all 4 x 4 label pairs."""
    options = [SUPPORTS, CONTRADICTS, NEUTRAL, UNAVAILABLE]
    for a, b in itertools.product(options, options):
        got = level("payment_failure", **{"payment_failure.stage_signature": a, "payment_failure.route_failure_rate": b})
        both_support, any_contra = (a, b) == (SUPPORTS, SUPPORTS), CONTRADICTS in (a, b)
        if both_support:
            assert got == "High"
        elif any_contra:  # both signals of this cause are critical
            assert got == "Low"
        elif SUPPORTS in (a, b):
            assert got == "Medium"
        else:
            assert got == "Low"


# ------------------------------------------------------------------------------------------------------------------ ranking
def test_ties_break_in_the_fixed_order_and_the_residual_cause_goes_last():
    tied = [grade(SPEC, c, labels_for(c)) for c in reversed(list(SPEC.causes.cause))]
    assert [v.cause for v in rank(SPEC, tied)] == list(SPEC.thresholds.tie_break.order)
    assert rank(SPEC, tied)[-1].cause == "traffic_mix"
    assert [v.cause for v in rank(SPEC, list(reversed(tied)))] == [
        v.cause for v in rank(SPEC, tied)
    ]  # input order does not matter


def test_level_then_score_decide_before_the_tie_order():
    low_first = grade(SPEC, "ranking", labels_for("ranking"))  # first in the tie order, but nothing supports it
    mix = grade(SPEC, "traffic_mix", labels_for("traffic_mix", **{"mix.mix_effect_share": SUPPORTS}))
    assert [v.cause for v in rank(SPEC, [low_first, mix])] == ["traffic_mix", "ranking"]
    a = grade(SPEC, "latency", labels_for("latency", **{"latency.percentiles_rise": SUPPORTS}))
    b = grade(SPEC, "payment_failure", labels_for("payment_failure", **{"payment_failure.stage_signature": SUPPORTS}))
    assert [v.cause for v in rank(SPEC, [b, a])] == ["latency", "payment_failure"]  # same level and score: the tie order


# ------------------------------------------------------------------------------------------------------------------ outcomes
def quiet_evidence() -> dict[tuple, Evidence]:
    """A complete, quiet evidence set (every tool answers, nothing moved), keyed by (tool, kind)."""
    items = [
        funnel(),
        ev("mix_vs_rate", {"mix_share_pct": 5.0, "rate_share_pct": 95.0}),
        ev("segment_breakdown", {"max_segment_fall_pct": 4.0, "max_segment_share_pct": 40.0, "max_segment_fall_p_value": 0.5}),
        ev("latency_stats", {"p95_ratio": 1.0, "timeout_ratio": 1.0, "timeout_rate": 0.0}),
        ev("replay_queries", {"quality_change_pct": 0.0}),
        ev("config_diff", {"max_setting_change_pct": 0.0, "n_settings_changed": 0}),
        ev("price_promo_history", {"price_index_change_pct": 0.0, "promo_coverage_change_pct": 0.0}),
        ev("inventory_stats", {"unavailable_rise_points": 0.0, "unavailable_ratio": 1.0, "top_unavailable_pct": 1.0}, data={"series": [{"hour": TRIGGER.isoformat()}]}),
        ev("checkout_diagnostics", {"promo_error_ratio": 1.0}, kind="promo_codes"),
        ev("checkout_diagnostics", {"threshold_now": 50.0, "threshold_base": 50.0, "fee_now": 4.0, "fee_base": 4.0}, kind="delivery_fee"),
        ev("checkout_diagnostics", {"route_failure_ratio": 1.0}, kind="payment"),
        log(),
    ]  # fmt: skip
    return {(e.tool, e.args.get("kind")): e for e in items}


FOOTPRINT = {
    "ranking": [
        log(change("ranker_config", 5.0)),
        ev("config_diff", {"max_setting_change_pct": 80.0, "n_settings_changed": 2}),
        funnel(click_share_change_pct=40.0, click_share_p_value=0.0001),
    ],
    "latency": [
        ev("latency_stats", {"p95_ratio": 3.0, "timeout_ratio": 20.0, "timeout_rate": 0.01}),
        log(change("deploy", 5.0, target="search")),
    ],
    "payment_failure": [
        funnel(checkout_completion_change_pct=30.0, checkout_completion_p_value=0.0001),
        ev("checkout_diagnostics", {"route_failure_ratio": 5.0}, kind="payment"),
    ],
}


def evidence_for(*causes: str, missing: tuple[str, ...] = ()) -> list[Evidence]:
    """Quiet evidence with the named causes' footprints laid over it (a footprint replaces the quiet record of the same tool)."""
    items = quiet_evidence()
    for cause in causes:
        for e in FOOTPRINT[cause]:
            items[(e.tool, e.args.get("kind"))] = e
    return [e for e in items.values() if e.tool not in missing]


def outcome(evidence, retest="confirmed") -> str:
    return decide(SPEC, evidence, Situation(ONSET, TRIGGER, retest)).outcome


def test_one_established_cause_is_the_outcome():
    assert outcome(evidence_for("ranking")) == "ranking"
    assert outcome(evidence_for("payment_failure")) == "payment_failure"


def test_two_established_causes_make_a_multi_cause_outcome_with_both_in_the_top_two():
    evidence = evidence_for("ranking")
    evidence = [e for e in evidence if e.tool != "latency_stats"] + [
        ev("latency_stats", {"p95_ratio": 3.0, "timeout_ratio": 20.0, "timeout_rate": 0.01})
    ]
    verdict = decide(SPEC, evidence, SIT)
    assert verdict.outcome == OUTCOME_MULTI_CAUSE and set(verdict.ranked[:2]) == {"ranking", "latency"}


def test_a_recovered_retest_gives_no_confirmed_drop_whatever_the_evidence_says():
    assert outcome(evidence_for("ranking"), "recovered") == OUTCOME_NO_CONFIRMED_DROP


@pytest.mark.parametrize("status", ["waiting", "not_yet_confirmable"])
def test_a_retest_that_is_not_decisive_gives_not_yet_confirmable(status):
    assert outcome(evidence_for("ranking"), status) == OUTCOME_NOT_YET_CONFIRMABLE


def test_an_unavailable_retest_is_missing_evidence_never_recovery():
    assert outcome(evidence_for("ranking"), "unavailable") == OUTCOME_EVIDENCE_MISSING


def test_complete_quiet_evidence_is_cause_unknown():
    assert outcome(evidence_for()) == OUTCOME_CAUSE_UNKNOWN


def test_a_supported_cause_whose_critical_signal_cannot_be_read_is_evidence_missing_not_a_verdict():
    """Cart per click fell (inventory support, not critical) while the availability data has a gap: do not name inventory."""
    evidence = [e for e in evidence_for() if e.tool not in ("funnel_compare", "inventory_stats")]
    evidence += [funnel(cart_per_click_change_pct=30.0), ev("inventory_stats", status="no_data")]
    assert outcome(evidence) == OUTCOME_EVIDENCE_MISSING


def test_mostly_blind_evidence_is_evidence_missing_not_cause_unknown():
    assert outcome([funnel()]) == OUTCOME_EVIDENCE_MISSING
    assert outcome([]) == OUTCOME_EVIDENCE_MISSING


def test_the_verdict_is_deterministic_and_serialisable():
    evidence = evidence_for("ranking")
    first, second = decide(SPEC, evidence, SIT), decide(SPEC, list(evidence), SIT)
    assert first == second and first.to_dict() == second.to_dict()
