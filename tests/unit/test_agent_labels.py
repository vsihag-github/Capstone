"""Snapshot/provenance and four-way signal labels; unsupported timing fails closed."""

from datetime import UTC, datetime, timedelta

import pytest

from rca.agent.labels import TOOLS, label_signal
from rca.core.spec import load_spec
from rca.tools.base import Evidence, Status

SPEC = load_spec()
ONSET = datetime(2025, 1, 3, 12)
AS_OF = ONSET + timedelta(minutes=15)
EID = "INV-1:E1"


def record(tool, numbers=None, data=None, *, status=Status.OK, as_of=AS_OF, start=None, end=None, args=None):
    return Evidence(
        tool=tool,
        args=args or {},
        as_of=as_of.isoformat(),
        status=status,
        summary="test",
        window=((start or ONSET - timedelta(hours=7)).isoformat(), (end or AS_OF).isoformat()),
        numbers=numbers or {},
        data=data or {},
    )


def evaluate(signal, evidence=None, **kwargs):
    return label_signal(signal, EID if evidence else None, evidence, SPEC, onset=ONSET, as_of=AS_OF, **kwargs)


@pytest.mark.parametrize(
    ("signal", "numbers", "support", "contradict"),
    [
        (
            "ranking.click_share_drop",
            {"click_share_change_pct": 12, "click_share_p_value": 0.001, "cart_per_click_change_pct": 2},
            {"click_share_change_pct": 6},
            {"click_share_change_pct": 4},
        ),
        ("ranking.replay_quality_drop", {"quality_change_pct": 12}, {"quality_change_pct": 6}, {"quality_change_pct": 2}),
        (
            "ranking.config_diff_material",
            {"n_settings_changed": 1, "max_setting_change_pct": 30},
            {"max_setting_change_pct": 15},
            {"n_settings_changed": 0, "max_setting_change_pct": 0},
        ),
        ("inventory.top_items_unavailable", {"top_unavailable_pct": 20}, {"top_unavailable_pct": 10}, {"top_unavailable_pct": 8}),
        (
            "inventory.cart_per_click_drop",
            {"cart_per_click_change_pct": 12},
            {"cart_per_click_change_pct": 5},
            {"cart_per_click_change_pct": 2},
        ),
        (
            "mix.mix_effect_share",
            {"mix_share_pct": 65, "rate_share_pct": 35},
            {"mix_share_pct": 40, "rate_share_pct": 60},
            {"mix_share_pct": 25, "rate_share_pct": 75},
        ),
        (
            "price.cart_per_click_drop",
            {"cart_per_click_change_pct": 12, "click_share_change_pct": 2},
            {"cart_per_click_change_pct": 5},
            {"cart_per_click_change_pct": 2},
        ),
        (
            "delivery_fee.stage_signature",
            {
                "checkout_start_change_pct": 12,
                "checkout_start_p_value": 0.001,
                "click_share_change_pct": 2,
                "cart_per_click_change_pct": 2,
            },
            {"checkout_start_change_pct": 7},
            {"checkout_start_change_pct": 2},
        ),
        (
            "payment_failure.stage_signature",
            {"checkout_completion_change_pct": 12, "checkout_completion_p_value": 0.001, "checkout_start_change_pct": 2},
            {"checkout_completion_change_pct": 7},
            {"checkout_completion_change_pct": 2},
        ),
    ],
)
def test_numeric_four_labels(signal, numbers, support, contradict):
    evidence = record(TOOLS[signal], numbers)
    assert evaluate(signal, evidence).label == "supports"
    assert evaluate(signal, record(TOOLS[signal], numbers | support)).label == "neutral"
    assert evaluate(signal, record(TOOLS[signal], numbers | contradict)).label == "contradicts"
    assert evaluate(signal).label == "unavailable"
    assert evaluate(signal, evidence).evidence_ids == (EID,)


@pytest.mark.parametrize(
    "signal",
    [
        "ranking.change_in_log",
        "inventory.feed_failure_logged",
        "mix.campaign_in_log",
        "price.change_in_log",
        "latency.deploy_in_log",
        "delivery_fee.policy_change_in_log",
    ],
)
def test_change_log_alignment_and_empty_vs_unavailable(signal):
    rules = SPEC.thresholds.signals[signal]
    change = {
        "type": rules["change_types"][0],
        "time": ONSET.isoformat(),
        "to": rules.get("status", "new"),
        "target": rules.get("service", "shop"),
    }
    evidence = record("change_log", data={"source_status": "available", "changes": [change]})
    result = evaluate(signal, evidence)
    assert (result.label, result.aligned) == ("supports", True)
    empty = evaluate(signal, record("change_log", data={"source_status": "available", "changes": []}))
    assert empty.label == (
        "contradicts" if signal in {"ranking.change_in_log", "delivery_fee.policy_change_in_log"} else "neutral"
    )
    assert evaluate(signal, record("change_log", status=Status.ERROR)).label == "unavailable"
    assert (
        evaluate(
            signal,
            record("change_log", data={"source_status": "available", "changes": [change]}, start=ONSET - timedelta(minutes=30)),
        ).label
        == "unavailable"
    )
    assert (
        evaluate(
            signal,
            record("change_log", data={"source_status": "available", "changes": [change]}, as_of=AS_OF + timedelta(minutes=5)),
        ).reason
        == "snapshot_mismatch"
    )


def test_log_no_premature_contradiction_and_no_future_change():
    signal = "ranking.change_in_log"
    empty = record("change_log", data={"source_status": "available", "changes": []}, end=ONSET + timedelta(minutes=5))
    assert evaluate(signal, empty).label == "unavailable"
    future = record(
        "change_log",
        data={
            "source_status": "available",
            "changes": [{"type": "ranker_config", "time": (AS_OF + timedelta(minutes=1)).isoformat()}],
        },
    )
    assert evaluate(signal, future).reason == "future_change"
    earlier = record(
        "change_log",
        data={
            "source_status": "available",
            "changes": [{"type": "ranker_config", "time": (ONSET - timedelta(hours=2)).isoformat()}],
        },
    )
    assert evaluate(signal, earlier).label == "neutral"


def test_provenance_status_and_unsupported():
    signal = "ranking.click_share_drop"
    evidence = record("funnel_compare", {"click_share_change_pct": 20})
    assert evaluate(signal, evidence).label == "unavailable"  # missing p and companion stage
    assert evaluate(signal, record("funnel_compare", status=Status.INCONSISTENT)).reason == "data_inconsistency"
    assert evaluate(signal, record("funnel_compare", status=Status.NO_DATA)).reason == "no_data_in_window"
    assert evaluate(signal, record("funnel_compare", status=Status.INSUFFICIENT_DATA)).reason == "insufficient_data"
    assert evaluate(signal, record("change_log")).reason == "wrong_tool"
    later = record("funnel_compare", as_of=AS_OF.replace(tzinfo=UTC) + timedelta(minutes=1))
    assert evaluate(signal, later).reason == "snapshot_mismatch"
    provisional = record("funnel_compare", {"click_share_change_pct": 12, "click_share_p_value": 0.001,
                                             "cart_per_click_change_pct": 2}).model_copy(update={"provisional": True})
    assert evaluate(signal, provisional).reason == "provisional_data"
    filtered = record("change_log", data={"source_status": "available", "changes": []},
                      args={"types": ["feed_sync"]})
    assert evaluate("ranking.change_in_log", filtered).reason == "change_log_filtered"
    assert evaluate("text.ranking", evidence).reason == "validated_text_finding_required"
    with pytest.raises(ValueError, match="unsupported signal"):
        evaluate("text.not_a_cause", evidence)


@pytest.mark.parametrize(
    ("signal", "numbers", "expected"),
    [
        ("inventory.unavailable_rise", {"unavailable_rise_points": 0.5, "unavailable_ratio": 1.1}, "contradicts"),
        ("latency.percentiles_rise", {"p95_ratio": 1.0, "timeout_ratio": 1.1}, "contradicts"),
        ("payment_failure.route_failure_rate", {"route_failure_ratio": 1}, "contradicts"),
        ("price_promo.promo_code_errors", {"promo_error_ratio": 1}, "contradicts"),
    ],
)
def test_untimed_aggregates_cannot_support_time_aligned_signal(signal, numbers, expected):
    kind = {"payment_failure.route_failure_rate": "payment", "price_promo.promo_code_errors": "promo_codes"}
    data = {"kind": kind[signal]} if signal in kind else {}
    assert evaluate(signal, record(TOOLS[signal], numbers, data)).label == expected
    assert evaluate(signal, record(TOOLS[signal], {key: 100 for key in numbers}, data)).label == "unavailable"


def test_price_onset_comparison_supports_category_change_despite_pooled_flat_average():
    evidence = record("price_promo_history", {"price_index_change_pct": -0.34, "promo_coverage_change_pct": 0},
                      {"onset_comparisons": [{"category": "electronics", "before_hour": (ONSET - timedelta(hours=1)).isoformat(),
                                               "after_hour": (ONSET + timedelta(minutes=10)).isoformat(),
                                               "price_change_pct": 35, "promo_coverage_change_pct": 0}]})
    result = evaluate("price.change_in_data", evidence)
    assert (result.label, result.aligned) == ("supports", False)
    assert evaluate("price.change_in_data", record("price_promo_history", {"price_index_change_pct": 0},
                                                  {"onset_comparisons": []})).label == "unavailable"
    assert evaluate("price.change_in_data", evidence.model_copy(update={"data": {
        "onset_comparisons": [{**evidence.data["onset_comparisons"][0], "after_hour":
                               (AS_OF + timedelta(hours=1)).isoformat()}]}})).label == "unavailable"
    flat = evidence.model_copy(update={"data": {"onset_comparisons": [
        {**evidence.data["onset_comparisons"][0], "price_change_pct": 0.2}]}})
    assert evaluate("price.change_in_data", flat).label == "contradicts"


def test_no_fee_material_contradiction_without_all_measures():
    signal = "delivery_fee.fee_material"
    data = {"kind": "delivery_fee"}
    assert evaluate(signal, record(TOOLS[signal], {"fee_now": 3, "fee_base": 2}, data)).label == "supports"
    assert evaluate(signal, record(TOOLS[signal], {"fee_now": 2, "fee_base": 2}, data)).label == "neutral"
    assert evaluate(signal, record(TOOLS[signal], {"fee_charged_pct": 30, "fee_charged_base_pct": 10}, data)).label == "neutral"
    assert (
        evaluate(
            signal,
            record(
                TOOLS[signal],
                {
                    "fee_now": 2,
                    "fee_base": 2,
                    "threshold_now": 20,
                    "threshold_base": 20,
                    "fee_charged_pct": 20,
                    "fee_charged_base_pct": 20,
                },
                data,
            ),
        ).label
        == "neutral"
    )
