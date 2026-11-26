"""Code-owned, snapshot-bound evidence tests. Never rank causes or inspect hidden truth.

Only evaluate published tool fields. An absent field is not a zero, and an empty
available change log is not the same thing as a failed change-log query.
"""

from collections.abc import Mapping
from datetime import datetime, timedelta
from math import isfinite

from rca.agent.ranking import SignalFinding
from rca.core.spec import Spec
from rca.telemetry.reader import naive_utc
from rca.tools.base import Evidence, Status

# Signal -> expected published tool. Text findings require the separate validated
# extraction path; they cannot be inferred from a search result alone.
TOOLS = {
    "ranking.change_in_log": "change_log",
    "ranking.click_share_drop": "funnel_compare",
    "ranking.replay_quality_drop": "replay_queries",
    "ranking.config_diff_material": "config_diff",
    "inventory.unavailable_rise": "inventory_stats",
    "inventory.top_items_unavailable": "inventory_stats",
    "inventory.feed_failure_logged": "change_log",
    "inventory.cart_per_click_drop": "funnel_compare",
    "mix.mix_effect_share": "mix_vs_rate",
    "mix.segment_rates_flat": "segment_breakdown",
    "mix.campaign_in_log": "change_log",
    "price.change_in_data": "price_promo_history",
    "price.cart_per_click_drop": "funnel_compare",
    "price.change_in_log": "change_log",
    "latency.percentiles_rise": "latency_stats",
    "latency.drop_is_broad": "segment_breakdown",
    "latency.deploy_in_log": "change_log",
    "delivery_fee.stage_signature": "funnel_compare",
    "delivery_fee.policy_change_in_log": "change_log",
    "delivery_fee.fee_material": "checkout_diagnostics",
    "payment_failure.stage_signature": "funnel_compare",
    "payment_failure.route_failure_rate": "checkout_diagnostics",
    "price_promo.promo_code_errors": "checkout_diagnostics",
}

DIAGNOSTIC_KINDS = {
    "delivery_fee.fee_material": "delivery_fee",
    "payment_failure.route_failure_rate": "payment",
    "price_promo.promo_code_errors": "promo_codes",
}

LOG_SIGNALS = {
    "ranking.change_in_log",
    "inventory.feed_failure_logged",
    "mix.campaign_in_log",
    "price.change_in_log",
    "latency.deploy_in_log",
    "delivery_fee.policy_change_in_log",
}


def _timestamp(value: str | datetime) -> datetime:
    return naive_utc(datetime.fromisoformat(value) if isinstance(value, str) else value)


def _number(evidence: Evidence, key: str) -> float | None:
    value = evidence.numbers.get(key)
    if isinstance(value, (float, int)) and not isinstance(value, bool) and isfinite(value):
        return float(value)
    return None


def _numbers(evidence: Evidence, *keys: str) -> tuple[float, ...] | None:
    values = tuple(_number(evidence, key) for key in keys)
    return None if any(value is None for value in values) else values  # type: ignore[return-value]


def _classify(supports: bool, contradicts: bool) -> str:
    if supports and contradicts:
        return "unavailable"  # inconsistent input, never pick a favorable side
    if supports:
        return "supports"
    if contradicts:
        return "contradicts"
    return "neutral"


def _numeric(signal: str, evidence: Evidence, rules: Mapping) -> tuple[str, bool, str]:
    """Percent-valued fields are compared to fractional thresholds multiplied by 100."""

    def n(*keys: str) -> tuple[float, ...] | None:
        return _numbers(evidence, *keys)

    if signal == "ranking.click_share_drop":
        v = n("click_share_change_pct", "click_share_p_value", "cart_per_click_change_pct")
        if v:
            click, p, cart = v
            return (
                _classify(
                    click >= 100 * rules["supports_min_drop"]
                    and p < rules["p_value_max"]
                    and abs(cart) <= 100 * rules["cart_within"],
                    click < 100 * rules["contradicts_max_drop"],
                ),
                False,
                "",
            )
    elif signal == "ranking.replay_quality_drop":
        v = n("quality_change_pct")
        if v:
            return (
                _classify(v[0] >= 100 * rules["supports_min_drop"], abs(v[0]) < 100 * rules["contradicts_max_change"]),
                False,
                "",
            )
    elif signal == "ranking.config_diff_material":
        v = n("n_settings_changed", "max_setting_change_pct")
        if v:
            return (
                _classify(
                    v[0] > 0 and v[1] >= 100 * rules["supports_min_change"],
                    v[0] == 0 and v[1] == 100 * rules["contradicts_max_change"],
                ),
                False,
                "",
            )
    elif signal == "inventory.unavailable_rise":
        v = n("unavailable_rise_points", "unavailable_ratio")
        if v and v[0] < 100 * rules["contradicts_max_rise_points"]:
            return "contradicts", False, ""
        # A pooled rise does not establish when the rise began.
    elif signal == "inventory.top_items_unavailable":
        v = n("top_unavailable_pct")
        if v:
            return _classify(v[0] >= 100 * rules["supports_min_share"], v[0] <= 100 * rules["contradicts_max_share"]), False, ""
    elif signal == "inventory.cart_per_click_drop":
        v = n("cart_per_click_change_pct")
        if v:
            return _classify(v[0] >= 100 * rules["supports_min_drop"], v[0] < 100 * rules["contradicts_max_drop"]), False, ""
    elif signal == "mix.mix_effect_share":
        v = n("mix_share_pct", "rate_share_pct")
        if v:
            return (
                _classify(
                    v[0] >= 100 * rules["supports_min_mix_share"] and v[1] <= 100 * rules["supports_max_rate_share"],
                    v[0] <= 100 * rules["contradicts_max_mix_share"],
                ),
                False,
                "",
            )
    elif signal == "mix.segment_rates_flat":
        # A skipped segment may itself carry >=15% of all traffic: cannot prove "every".
        rows = evidence.data.get("segments")
        if not isinstance(rows, list) or evidence.data.get("skipped"):
            return "unavailable", False, "segment_coverage_unknown"
        large = [
            r
            for r in rows
            if isinstance(r, dict)
            and isinstance(r.get("traffic_share_pct"), (int, float))
            and r["traffic_share_pct"] >= 100 * rules["segment_min_traffic_share"]
        ]
        if large and all(
            isinstance(r.get("change_pct"), (int, float)) and isinstance(r.get("p_value"), (int, float)) for r in large
        ):
            return (
                _classify(
                    all(r["change_pct"] < 100 * rules["supports_max_fall"] for r in large),
                    any(
                        r["change_pct"] >= 100 * rules["contradicts_min_fall"] and r["p_value"] < rules["p_value_max"]
                        for r in large
                    ),
                ),
                False,
                "",
            )
    elif signal == "price.change_in_data":
        comparisons = evidence.data.get("onset_comparisons")
        if not isinstance(comparisons, list) or not comparisons:
            return "unavailable", False, "onset_snapshots_missing"
        values = []
        for row in comparisons:
            if not isinstance(row, dict):
                return "unavailable", False, "invalid_onset_comparison"
            price, coverage = row.get("price_change_pct"), row.get("promo_coverage_change_pct")
            if (not isinstance(price, (int, float)) or isinstance(price, bool) or not isfinite(price)
                    or not isinstance(coverage, (int, float)) or isinstance(coverage, bool) or not isfinite(coverage)):
                return "unavailable", False, "invalid_onset_comparison"
            values.append((price, coverage))
        supports = any(price >= 100 * rules["supports_min_price_rise"] or
                       coverage >= 100 * rules["supports_min_coverage_drop"] for price, coverage in values)
        contradicts = all(abs(price) < 100 * rules["contradicts_max_price_change"] and
                          abs(coverage) < 100 * rules["contradicts_max_coverage_change"] for price, coverage in values)
        # Hourly snapshots bracket the onset, but cannot prove the change happened
        # inside the narrower alignment window. Keep the support unaligned.
        return _classify(supports, contradicts), False, ""
    elif signal == "price.cart_per_click_drop":
        v = n("cart_per_click_change_pct", "click_share_change_pct")
        if v:
            return (
                _classify(
                    v[0] >= 100 * rules["supports_min_drop"] and abs(v[1]) <= 100 * rules["click_within"],
                    v[0] < 100 * rules["contradicts_max_drop"],
                ),
                False,
                "",
            )
    elif signal == "latency.percentiles_rise":
        v = n("p95_ratio", "timeout_ratio")
        if v and v[0] <= rules["contradicts_max_p95_ratio"] and v[1] <= rules["contradicts_max_timeout_ratio"]:
            return "contradicts", False, ""
        # Aggregate latency ratios cannot establish the start time.
    elif signal == "latency.drop_is_broad":
        v = n("max_segment_share_pct")
        if v and evidence.args.get("stage") == "kpi" and not evidence.data.get("skipped"):
            return (
                _classify(
                    v[0] <= 100 * rules["supports_max_segment_share"], v[0] >= 100 * rules["contradicts_min_segment_share"]
                ),
                False,
                "",
            )
    elif signal in {"delivery_fee.stage_signature", "payment_failure.stage_signature"}:
        stage = "checkout_start" if signal.startswith("delivery_fee") else "checkout_completion"
        others = ("click_share", "cart_per_click") if stage == "checkout_start" else ("checkout_start",)
        v = n(f"{stage}_change_pct", f"{stage}_p_value", *(f"{other}_change_pct" for other in others))
        if v:
            limit = rules["other_stages_within"] if stage == "checkout_start" else rules["start_within"]
            return (
                _classify(
                    v[0] >= 100 * rules["supports_min_drop"]
                    and v[1] < rules["p_value_max"]
                    and all(abs(x) <= 100 * limit for x in v[2:]),
                    v[0] < 100 * rules["contradicts_max_drop"],
                ),
                False,
                "",
            )
    elif signal == "delivery_fee.fee_material":
        pairs = [
            (n("threshold_now", "threshold_base")),
            (n("fee_now", "fee_base")),
            (n("fee_charged_pct", "fee_charged_base_pct")),
        ]
        available = [pair for pair in pairs if pair is not None and pair[1] > 0]
        if available:
            support = any(
                pair is not None
                and pair[1] > 0
                and index != 2  # published fee share covers checkout starts, not the plan's carts
                and pair[0] / pair[1] - 1 >= rules["supports_min_raise"]
                for index, pair in enumerate(pairs)
            )
            # The published share is of checkout starts, not carts. It cannot prove
            # the plan's "neither changed" contradiction, even if all fields match.
            if support:
                return "supports", False, ""
            return "neutral", False, "fee_share_not_cart_coverage"
    elif signal == "payment_failure.route_failure_rate":
        v = n("route_failure_ratio")
        if v and abs(v[0] - 1) <= rules["contradicts_max_deviation"]:
            return "contradicts", False, ""
        # Route aggregate ratio alone cannot establish a start time.
    elif signal == "price_promo.promo_code_errors":
        v = n("promo_error_ratio")
        # A ratio alone cannot prove an end date, but can contradict a rate rise.
        if v and abs(v[0] - 1) <= rules["contradicts_max_deviation"]:
            return "contradicts", False, ""
    return "unavailable", False, "missing_required_fields_or_timing"


def label_signal(
    signal: str,
    evidence_id: str | None,
    evidence: Evidence | None,
    spec: Spec,
    *,
    onset: datetime | None,
    as_of: datetime,
) -> SignalFinding:
    """Label one signal from one cited tool record at the investigation's exact snapshot.

    Caller must supply the stored investigation evidence ID; this function never
    searches for evidence or substitutes a later record for a missing one.
    """
    if signal not in TOOLS:
        if signal.startswith("text.") and any(signal == item.id for _, item in spec.causes.all_signals()):
            return SignalFinding(signal=signal, label="unavailable", reason="validated_text_finding_required")
        raise ValueError(f"unsupported signal: {signal}")
    if signal not in spec.thresholds.signals:
        raise ValueError(f"missing thresholds: {signal}")
    reason = "not_run"
    if evidence is None or not evidence_id:
        return SignalFinding(signal=signal, label="unavailable", reason=reason)
    if evidence.tool != TOOLS[signal]:
        reason = "wrong_tool"
    elif _timestamp(evidence.as_of) != naive_utc(as_of):
        reason = "snapshot_mismatch"
    elif evidence.window and (
        _timestamp(evidence.window[0]) > _timestamp(evidence.window[1]) or _timestamp(evidence.window[1]) > naive_utc(as_of)
    ):
        reason = "invalid_window"
    elif evidence.status != Status.OK:
        reason = evidence.unavailable_reason or "tool_error"
    elif evidence.provisional:
        reason = "provisional_data"
    elif signal in DIAGNOSTIC_KINDS and evidence.data.get("kind") != DIAGNOSTIC_KINDS[signal]:
        reason = "wrong_diagnostic_kind"
    else:
        reason = ""
    if reason:
        return SignalFinding(signal=signal, label="unavailable", reason=reason)
    rules = spec.thresholds.signals[signal]
    if signal in LOG_SIGNALS:
        label, aligned, reason = _log(signal, evidence, rules, onset, as_of, spec)
    elif signal == "price.change_in_data":
        if onset is None:
            return SignalFinding(signal=signal, label="unavailable", evidence_ids=(evidence_id,), reason="onset_unknown")
        comparisons = evidence.data.get("onset_comparisons")
        try:
            valid = isinstance(comparisons, list) and all(
                isinstance(row, dict)
                and _timestamp(row["before_hour"]) < naive_utc(onset) <= _timestamp(row["after_hour"])
                and _timestamp(row["after_hour"]) <= naive_utc(as_of)
                for row in comparisons
            )
        except (KeyError, TypeError, ValueError):
            valid = False
        if not valid:
            return SignalFinding(signal=signal, label="unavailable", evidence_ids=(evidence_id,),
                                 reason="invalid_onset_comparison")
        label, aligned, reason = _numeric(signal, evidence, rules)
    else:
        label, aligned, reason = _numeric(signal, evidence, rules)
    return SignalFinding(signal=signal, label=label, evidence_ids=(evidence_id,), aligned=aligned, reason=reason)


def _log(
    signal: str, evidence: Evidence, rules: Mapping, onset: datetime | None, as_of: datetime, spec: Spec
) -> tuple[str, bool, str]:
    if onset is None or evidence.data.get("source_status") != "available" or not isinstance(evidence.data.get("changes"), list):
        return "unavailable", False, "onset_or_log_coverage_unknown"
    before = spec.thresholds.alignment.before_minutes
    after = spec.thresholds.alignment.after_minutes
    start = naive_utc(onset) - timedelta(minutes=before)
    end = naive_utc(onset) + timedelta(minutes=after)
    window = evidence.window
    if window is None or _timestamp(window[0]) > start or _timestamp(window[1]) < min(end, naive_utc(as_of)):
        return "unavailable", False, "alignment_window_not_covered"
    matches = []
    lookback = naive_utc(onset) - timedelta(hours=spec.thresholds.alignment.contradict_lookback_hours)
    earlier = False
    for change in evidence.data["changes"]:
        if not isinstance(change, dict) or not isinstance(change.get("time"), str):
            return "unavailable", False, "invalid_change_record"
        try:
            moment = _timestamp(change["time"])
        except ValueError:
            return "unavailable", False, "invalid_change_record"
        if moment > naive_utc(as_of):
            return "unavailable", False, "future_change"
        if change.get("type") not in rules["change_types"]:
            continue
        if "status" in rules and change.get("to") != rules["status"]:
            continue
        if "service" in rules and change.get("target") != rules["service"]:
            continue
        if start <= moment <= end:
            matches.append(change)
        elif lookback <= moment < start:
            earlier = True
    if matches:
        return "supports", True, ""
    if signal not in {"ranking.change_in_log", "delivery_fee.policy_change_in_log"}:
        return "neutral", False, "no_matching_change"
    selected_types = evidence.args.get("types")
    if selected_types is not None and not set(rules["change_types"]).issubset(set(selected_types)):
        return "unavailable", False, "change_log_filtered"
    if _timestamp(window[0]) > lookback or _timestamp(window[1]) < end or naive_utc(as_of) < end:
        return "unavailable", False, "contradiction_window_not_covered"
    return ("neutral", False, "earlier_change_outside_alignment") if earlier else ("contradicts", False, "")
