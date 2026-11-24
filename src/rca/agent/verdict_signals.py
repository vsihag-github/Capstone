"""The signal evaluators of the verdict engine: one label per signal of spec/causes.toml.

A label is supports, contradicts, neutral or unavailable.

Split out of `verdict.py` to keep each file under 600 lines. Thresholds come from `spec/thresholds.toml`; evidence is read, never
changed. An unavailable answer (a tool that failed, a number it did not give, a tool not run) is never read as zero.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from rca.core.constants import LIMITS
from rca.core.spec import Spec
from rca.tools import Evidence

SUPPORTS, CONTRADICTS, NEUTRAL, UNAVAILABLE = "supports", "contradicts", "neutral", "unavailable"
TEXT_PREFIX = "text."
LEVEL_RANK = {"High": 3, "Medium": 2, "Low": 1}
REASON = {
    "no_data": "no_data_in_window",
    "insufficient_data": "insufficient_data",
    "inconsistent": "data_inconsistency",
    "error": "tool_error",
}


@dataclass(frozen=True)
class Label:
    signal: str
    cause: str
    label: str
    reason: str = ""  # for unavailable: one of UNAVAILABLE_REASONS; otherwise a short note
    evidence_index: int | None = None  # which evidence record decided it (position in the list given to `decide`)
    critical: bool = False
    aligned: bool = False


@dataclass(frozen=True)
class Situation:
    """What the verdict needs to know about the incident besides the evidence."""

    onset: datetime | None = None
    trigger_bucket: datetime | None = None
    retest: str = "confirmed"  # the Retest status


# ------------------------------------------------------------------------------------------------------------ evidence access
class Box:
    """The evidence of one investigation, with the lookups a signal needs."""

    def __init__(self, spec: Spec, evidence: Sequence[Evidence], situation: Situation):
        self.spec, self.evidence, self.situation = spec, list(evidence), situation
        self.th = spec.thresholds

    def find(self, tool: str, **args: object) -> tuple[int, Evidence] | None:
        for index, item in enumerate(self.evidence):
            if item.tool == tool and all(item.args.get(k) == v for k, v in args.items()):
                return index, item
        return None

    def sig(self, signal_id: str) -> dict:
        return self.th.signals[signal_id]

    # ---- time alignment ----------------------------------------------------------------------------------------------------
    def aligned(self, change: dict) -> bool:
        """The spec's alignment window around the estimated onset; plus: a change inside the trigger bucket counts too, because
        the estimated onset runs early (the detector backs up to the start of the run) and an alarm cannot precede its cause."""
        gap = change.get("minutes_before_onset")
        if gap is None:
            return False
        window = self.th.alignment
        if -window.after_minutes <= gap <= window.before_minutes:
            return True
        onset, bucket = self.situation.onset, self.situation.trigger_bucket
        if onset is not None and bucket is not None:
            reach = (onset - (bucket + timedelta(minutes=LIMITS.bucket_minutes))).total_seconds() / 60
            return reach <= gap <= window.before_minutes
        return False

    def in_lookback(self, change: dict) -> bool:
        gap = change.get("minutes_before_onset")
        return gap is not None and gap <= self.th.alignment.contradict_lookback_hours * 60


def unavailable(item: Evidence | None, index: int | None) -> tuple[str, int | None] | None:
    """(reason, index) when the evidence is not an answer; None when it is."""
    if item is None:
        return "not_run", None
    reason = REASON.get(item.status.value)
    return (reason, index) if reason else None


def number(item: Evidence, key: str) -> float | None:
    return item.numbers.get(key)


# ------------------------------------------------------------------------------------------------------- the signal evaluators
Outcome = tuple[str, str, int | None]  # (label, reason, evidence index)


def _missing(reason: str, index: int | None = None) -> Outcome:
    return UNAVAILABLE, reason, index


def _numeric(
    box: Box, tool: str, keys: Sequence[str], rule: Callable[[dict[str, float], Evidence], tuple[str, str]], **args: object
) -> Outcome:
    found = box.find(tool, **args)
    index, item = found if found else (None, None)
    gone = unavailable(item, index)
    if gone:
        return _missing(*gone)
    missing = [k for k in keys if number(item, k) is None]
    if missing:
        return _missing("insufficient_data", index)
    label, why = rule({k: number(item, k) for k in keys}, item)
    return label, why, index


def _funnel(
    box: Box, signal_id: str, keys: Sequence[str], rule: Callable[[dict[str, float], Evidence], tuple[str, str]]
) -> Outcome:
    return _numeric(box, "funnel_compare", keys, rule)


def _pc(th: dict, key: str) -> float:
    return th[key] * 100.0  # thresholds are fractions; the tools report percent


def _log_signal(box: Box, signal_id: str, match: Callable[[dict], bool], can_contradict: bool) -> Outcome:
    found = box.find("change_log")
    index, item = found if found else (None, None)
    gone = unavailable(item, index)
    if gone:
        return _missing(*gone)
    if item.data.get("source_status") == "unavailable":
        return _missing("tool_error", index)
    hits = [c for c in item.data.get("changes", []) if match(c)]
    if any(box.aligned(c) for c in hits):
        return SUPPORTS, "aligned change logged", index
    if not can_contradict:
        return NEUTRAL, "no aligned change", index
    lookback = box.th.alignment.contradict_lookback_hours * 60
    start = item.window[0] if item.window else None
    onset = box.situation.onset
    if start is not None and onset is not None and (onset - datetime.fromisoformat(start)).total_seconds() / 60 < lookback - 1:
        return NEUTRAL, "the log window is shorter than the look-back", index
    if not any(box.in_lookback(c) for c in hits):
        return CONTRADICTS, "no such change in the look-back window", index
    return NEUTRAL, "a change exists but outside the alignment window", index


def _types(signal_id: str, box: Box) -> tuple[str, ...]:
    return tuple(box.sig(signal_id)["change_types"])


def _ranking_click(box: Box, sid: str) -> Outcome:
    th = box.sig(sid)

    def rule(n, _):
        if (
            n["click_share_change_pct"] >= _pc(th, "supports_min_drop")
            and n["click_share_p_value"] < th["p_value_max"]
            and abs(n["cart_per_click_change_pct"]) <= _pc(th, "cart_within")
        ):
            return SUPPORTS, "click share fell, cart per click held"
        if n["click_share_change_pct"] < _pc(th, "contradicts_max_drop"):
            return CONTRADICTS, "click share fell too little"
        return NEUTRAL, "in between"

    return _funnel(box, sid, ("click_share_change_pct", "click_share_p_value", "cart_per_click_change_pct"), rule)


def _cart_drop(box: Box, sid: str, other: str | None) -> Outcome:
    th = box.sig(sid)
    keys = ("cart_per_click_change_pct",) + ((other,) if other else ())

    def rule(n, _):
        drop = n["cart_per_click_change_pct"]
        if drop >= _pc(th, "supports_min_drop") and (other is None or abs(n[other]) <= _pc(th, "click_within")):
            return SUPPORTS, "cart per click fell"
        if drop < _pc(th, "contradicts_max_drop"):
            return CONTRADICTS, "cart per click fell too little"
        return NEUTRAL, "in between"

    return _funnel(box, sid, keys, rule)


def _stage_signature(box: Box, sid: str, stage: str, others: tuple[str, ...], within_key: str) -> Outcome:
    th = box.sig(sid)
    keys = (f"{stage}_change_pct", f"{stage}_p_value", *others)

    def rule(n, _):
        if (
            n[f"{stage}_change_pct"] >= _pc(th, "supports_min_drop")
            and n[f"{stage}_p_value"] < th["p_value_max"]
            and all(abs(n[o]) <= _pc(th, within_key) for o in others)
        ):
            return SUPPORTS, f"{stage} fell, other stages held"
        if n[f"{stage}_change_pct"] < _pc(th, "contradicts_max_drop"):
            return CONTRADICTS, f"{stage} fell too little"
        return NEUTRAL, "in between"

    return _funnel(box, sid, keys, rule)


def _replay(box: Box, sid: str) -> Outcome:
    th = box.sig(sid)

    def rule(n, _):
        change = n["quality_change_pct"]
        if change >= _pc(th, "supports_min_drop"):
            return SUPPORTS, "replay quality fell"
        if abs(change) < _pc(th, "contradicts_max_change"):
            return CONTRADICTS, "replay quality unchanged"
        return NEUTRAL, "in between"

    return _numeric(box, "replay_queries", ("quality_change_pct",), rule)


def _config(box: Box, sid: str) -> Outcome:
    th = box.sig(sid)

    def rule(n, _):
        if n["max_setting_change_pct"] >= _pc(th, "supports_min_change"):
            return SUPPORTS, "a setting changed materially"
        if n["n_settings_changed"] <= th["contradicts_max_change"]:
            return CONTRADICTS, "no setting changed"
        return NEUTRAL, "small changes only"

    return _numeric(box, "config_diff", ("max_setting_change_pct", "n_settings_changed"), rule)


def _snapshot_guard(box: Box, outcome: Outcome) -> Outcome:
    """Hourly snapshots lag: the newest one may predate the fault, and then "no rise" is no answer. A contradiction is
    allowed only
    when the newest snapshot hour starts at or after the end of the trigger bucket; before that the signal is unavailable."""
    label, reason, index = outcome
    if label != CONTRADICTS or index is None:
        return outcome
    series = box.evidence[index].data.get("series") or []
    anchor = box.situation.trigger_bucket or box.situation.onset
    if not series or anchor is None:
        return outcome
    newest = datetime.fromisoformat(series[-1]["hour"])
    if newest < anchor + timedelta(minutes=LIMITS.bucket_minutes):
        return _missing("no_data_in_window", index)
    return outcome


def _inventory_rise(box: Box, sid: str) -> Outcome:
    th = box.sig(sid)

    def rule(n, _):
        rise = n["unavailable_rise_points"]
        if rise >= _pc(th, "supports_min_rise_points") and n["unavailable_ratio"] >= th["supports_min_ratio"]:
            return SUPPORTS, "unavailable share rose"
        if rise < _pc(th, "contradicts_max_rise_points"):
            return CONTRADICTS, "unavailable share did not rise"
        return NEUTRAL, "in between"

    return _snapshot_guard(box, _numeric(box, "inventory_stats", ("unavailable_rise_points", "unavailable_ratio"), rule))


def _top_items(box: Box, sid: str) -> Outcome:
    th = box.sig(sid)

    def rule(n, _):
        share = n["top_unavailable_pct"]
        if share >= _pc(th, "supports_min_share"):
            return SUPPORTS, "top items unavailable"
        if share <= _pc(th, "contradicts_max_share"):
            return CONTRADICTS, "top items available"
        return NEUTRAL, "in between"

    return _numeric(box, "inventory_stats", ("top_unavailable_pct",), rule)


def _feed_failed(box: Box, sid: str) -> Outcome:
    status = box.sig(sid)["status"]
    return _log_signal(box, sid, lambda c: c["type"] in _types(sid, box) and str(c.get("to", "")).startswith(status), False)


def _mix_share(box: Box, sid: str) -> Outcome:
    th = box.sig(sid)

    def rule(n, _):
        if n["mix_share_pct"] >= _pc(th, "supports_min_mix_share") and n["rate_share_pct"] <= _pc(th, "supports_max_rate_share"):
            return SUPPORTS, "the mix explains the change"
        if n["mix_share_pct"] <= _pc(th, "contradicts_max_mix_share"):
            return CONTRADICTS, "the mix explains little"
        return NEUTRAL, "in between"

    return _numeric(box, "mix_vs_rate", ("mix_share_pct", "rate_share_pct"), rule)


def _segments_flat(box: Box, sid: str) -> Outcome:
    th = box.sig(sid)
    found = box.find("segment_breakdown")
    index, item = found if found else (None, None)
    gone = unavailable(item, index)
    if gone:
        return _missing(*gone)
    fall = number(item, "max_segment_fall_pct")
    if fall is None:
        return _missing("insufficient_data", index)  # no segment is large enough to test
    p_value = number(item, "max_segment_fall_p_value")
    if fall >= _pc(th, "contradicts_min_fall") and p_value is not None and p_value < th["p_value_max"]:
        return CONTRADICTS, "a large segment fell", index
    if fall < _pc(th, "supports_max_fall"):
        return SUPPORTS, "every large segment held", index
    return NEUTRAL, "in between", index


def _price_data(box: Box, sid: str) -> Outcome:
    th = box.sig(sid)

    def rule(n, item):
        price, promo = n["price_index_change_pct"], number(item, "promo_coverage_change_pct")
        if price >= _pc(th, "supports_min_price_rise") or (promo is not None and promo >= _pc(th, "supports_min_coverage_drop")):
            return SUPPORTS, "price or promotion moved"
        if abs(price) < _pc(th, "contradicts_max_price_change") and (
            promo is None or abs(promo) < _pc(th, "contradicts_max_coverage_change")
        ):
            return CONTRADICTS, "prices and promotions unchanged"
        return NEUTRAL, "in between"

    return _snapshot_guard(box, _numeric(box, "price_promo_history", ("price_index_change_pct",), rule))


def _latency(box: Box, sid: str) -> Outcome:
    th = box.sig(sid)

    def rule(n, item):
        timeouts = number(item, "timeout_rate")
        t_ratio = number(item, "timeout_ratio")
        if n["p95_ratio"] >= th["supports_min_p95_ratio"] or (
            t_ratio is not None
            and timeouts is not None
            and t_ratio >= th["supports_min_timeout_ratio"]
            and timeouts >= th["supports_min_timeout_rate"]
        ):
            return SUPPORTS, "response times rose"
        if n["p95_ratio"] <= th["contradicts_max_p95_ratio"] and (
            t_ratio is None or t_ratio <= th["contradicts_max_timeout_ratio"]
        ):
            return CONTRADICTS, "response times normal"
        return NEUTRAL, "in between"

    return _numeric(box, "latency_stats", ("p95_ratio",), rule)


def _broad(box: Box, sid: str) -> Outcome:
    th = box.sig(sid)

    def rule(n, _):
        share = n["max_segment_share_pct"]
        if share <= _pc(th, "supports_max_segment_share"):
            return SUPPORTS, "the drop is broad"
        if share >= _pc(th, "contradicts_min_segment_share"):
            return CONTRADICTS, "one segment explains the drop"
        return NEUTRAL, "in between"

    return _numeric(box, "segment_breakdown", ("max_segment_share_pct",), rule)


def _deploy(box: Box, sid: str) -> Outcome:
    service = box.sig(sid)["service"]
    return _log_signal(box, sid, lambda c: c["type"] in _types(sid, box) and c.get("target") == service, False)


def _fee(box: Box, sid: str) -> Outcome:
    th = box.sig(sid)

    def rule(n, _):
        raised = [n[a] / n[b] - 1 for a, b in (("threshold_now", "threshold_base"), ("fee_now", "fee_base")) if n[b]]
        if not raised:
            return NEUTRAL, "no base value"
        if max(raised) >= th["supports_min_raise"]:
            return SUPPORTS, "threshold or fee raised"
        if all(abs(r) < 1e-9 for r in raised):
            return CONTRADICTS, "threshold and fee unchanged"
        return NEUTRAL, "small change"

    return _numeric(
        box, "checkout_diagnostics", ("threshold_now", "threshold_base", "fee_now", "fee_base"), rule, kind="delivery_fee"
    )


def _route(box: Box, sid: str) -> Outcome:
    th = box.sig(sid)

    def rule(n, _):
        ratio = n["route_failure_ratio"]
        if ratio >= th["supports_min_ratio"]:
            return SUPPORTS, "primary route failing"
        if abs(ratio - 1.0) <= th["contradicts_max_deviation"]:
            return CONTRADICTS, "primary route normal"
        return NEUTRAL, "in between"

    return _numeric(box, "checkout_diagnostics", ("route_failure_ratio",), rule, kind="payment")


def _promo(box: Box, sid: str) -> Outcome:
    """Errors against baseline. A baseline of zero errors gives no finite ratio: errors now with none before count as an
    infinite rise.
    The code's end must fall in the alignment window: from the tool's own number, or from an aligned promotion change it lists."""
    th = box.sig(sid)
    found = box.find("checkout_diagnostics", kind="promo_codes")
    index, item = found if found else (None, None)
    gone = unavailable(item, index)
    if gone:
        return _missing(*gone)
    ratio = number(item, "promo_error_ratio")
    now, base = number(item, "promo_error_pct"), number(item, "promo_error_base_pct")
    if ratio is None and base == 0 and now:
        ratio = float("inf")
    if ratio is None:
        return _missing("insufficient_data", index)
    ended = number(item, "code_end_minutes_before_onset")
    window = box.th.alignment
    in_window = (ended is not None and -window.after_minutes <= ended <= window.before_minutes) or any(
        box.aligned(c) for c in item.data.get("changes", [])
    )
    if ratio >= th["supports_min_ratio"] and in_window:
        return SUPPORTS, "promo errors up, code ended in the window", index
    if abs(ratio - 1.0) <= th["contradicts_max_deviation"]:
        return CONTRADICTS, "promo errors normal", index
    return NEUTRAL, "in between", index


EVALUATORS: dict[str, Callable[[Box, str], Outcome]] = {
    "ranking.change_in_log": lambda b, s: _log_signal(b, s, lambda c: c["type"] in _types(s, b), True),
    "ranking.click_share_drop": _ranking_click,
    "ranking.replay_quality_drop": _replay,
    "ranking.config_diff_material": _config,
    "inventory.unavailable_rise": _inventory_rise,
    "inventory.top_items_unavailable": _top_items,
    "inventory.feed_failure_logged": _feed_failed,
    "inventory.cart_per_click_drop": lambda b, s: _cart_drop(b, s, None),
    "mix.mix_effect_share": _mix_share,
    "mix.segment_rates_flat": _segments_flat,
    "mix.campaign_in_log": lambda b, s: _log_signal(b, s, lambda c: c["type"] in _types(s, b), False),
    "price.change_in_data": _price_data,
    "price.cart_per_click_drop": lambda b, s: _cart_drop(b, s, "click_share_change_pct"),
    "price.change_in_log": lambda b, s: _log_signal(b, s, lambda c: c["type"] in _types(s, b), False),
    "latency.percentiles_rise": _latency,
    "latency.drop_is_broad": _broad,
    "latency.deploy_in_log": _deploy,
    "delivery_fee.stage_signature": lambda b, s: _stage_signature(
        b, s, "checkout_start", ("click_share_change_pct", "cart_per_click_change_pct"), "other_stages_within"
    ),
    "delivery_fee.policy_change_in_log": lambda b, s: _log_signal(b, s, lambda c: c["type"] in _types(s, b), True),
    "delivery_fee.fee_material": _fee,
    "payment_failure.stage_signature": lambda b, s: _stage_signature(
        b, s, "checkout_completion", ("checkout_start_change_pct",), "start_within"
    ),
    "payment_failure.route_failure_rate": _route,
    "price_promo.promo_code_errors": _promo,
}


def label_signal(box: Box, cause_id: str, signal, text: dict[str, tuple[str, str, int | None]] | None = None) -> Label:
    """One label for one signal. Text signals are not read by the code-only system: they are unavailable (`not_run`).

    `text` (the agent only) maps a text signal id to (label, reason, evidence index): a finding the agent's code has already
    gated (stage gate, two-call agreement, verbatim quote; `rca.agent.nodes.label`). A text signal never contradicts."""
    common = {"signal": signal.id, "cause": cause_id, "critical": signal.critical, "aligned": signal.aligned}
    if signal.id.startswith(TEXT_PREFIX):
        if text and signal.id in text:
            label, reason, index = text[signal.id]
            label = SUPPORTS if label == SUPPORTS else NEUTRAL
            return Label(label=label, reason=reason, evidence_index=index, **common)
        return Label(label=UNAVAILABLE, reason="not_run", **common)
    label, reason, index = EVALUATORS[signal.id](box, signal.id)
    if label == CONTRADICTS and not signal.contradicts:
        label = NEUTRAL  # a signal that "never contradicts" cannot be used against a cause
    return Label(label=label, reason=reason, evidence_index=index, **common)
