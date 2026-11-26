"""Spec-derived facts shared by the corpus generator and the audit (docs: corpus/AUDIT_GUIDELINES.md).

Nothing here is a free-standing constant about the shop: stages, baselines, drop ranges and actions all come from the spec.
"""

import re

from rca.core.spec import Spec

NO_STAGE = "overall_kpi"  # causes without a home stage (traffic mix) and cause-less records move the headline KPI only
PROMO_CODE_PREFIX = "promo_code"  # promo-code expiry shows at checkout completion, not add-to-cart (causes.price_promo)
TRANSIENT_MAX_PERCENT = 19  # a dip that recovers must derive severity "minor" (guideline G6)
TRAFFIC_MIX_NOTE = "document the shifted campaign audience; no shop rollback"
# a traffic-mix knob names the segment the campaign pulled in, so the record's slice must be that segment (causes.traffic_mix)
KNOB_SLICE = {"android_share": ("devices", "android"), "tail_share": ("query_types", "tail")}
_HOME_TO_STAGE = {
    "click": "click_share",
    "add_to_cart": "cart_per_click",
    "checkout_start": "checkout_start",
    "checkout_completion": "checkout_completion",
}
_SCALE_FIELD = {
    "click_share": "click_share",
    "cart_per_click": "cart_per_click",
    "checkout_start": "checkout_start_share",
    "checkout_completion": "checkout_completion_share",
}


def stages() -> set[str]:
    return {*_HOME_TO_STAGE.values(), NO_STAGE}


def cause_stage(spec: Spec, cause: str, setting: str) -> str:
    """The funnel stage where this cause shows up, given which knob the incident turned."""
    homes = spec.causes.cause[cause].home_stages
    if not homes:
        return NO_STAGE
    if len(homes) > 1 and setting.startswith(PROMO_CODE_PREFIX):
        return _HOME_TO_STAGE["checkout_completion"]
    return _HOME_TO_STAGE[homes[0]]


def valid_stages(spec: Spec, cause: str) -> set[str]:
    return {cause_stage(spec, cause, knob) for knob in spec.causes.cause[cause].knobs}


def stage_baseline_percent(spec: Spec, stage: str) -> float:
    scale = spec.shop.scale
    value = scale.kpi_baseline if stage == NO_STAGE else getattr(scale, _SCALE_FIELD[stage])
    return value * 100


def cause_cap(spec: Spec, cause: str) -> int:
    """Largest drop the cause can produce, parsed from its reachable_kpi_drop and clamped to the corpus maximum."""
    text = spec.causes.cause[cause].reachable_kpi_drop
    found = re.search(r"\d+ to (\d+)%", text) or re.search(r"(\d+)%", text)
    corpus_cap = round(spec.documents.corpus.magnitude_max * 100)
    return min(int(found.group(1)), corpus_cap) if found else corpus_cap


def kpi_stays_flat(spec: Spec, cause: str) -> bool:
    return "does not move" in spec.causes.cause[cause].reachable_kpi_drop


def severity_for(percent: int) -> str:
    return "critical" if percent >= 35 else "major" if percent >= 20 else "minor"


def cause_label(spec: Spec, cause: str) -> str:
    """Human name of a cause, taken from its runbook title ('Runbook: ranking regression')."""
    row = next(item for item in spec.documents.document if item.cause == cause)
    return row.title.removeprefix("Runbook: ")


def blamed_change_types(spec: Spec, cause: str) -> set[str]:
    """Change-log types this cause would be blamed for, from its log-based signals (payment_failure has none)."""
    return {
        change_type
        for signal in spec.causes.cause[cause].signals
        for change_type in spec.thresholds.signals.get(signal.id, {}).get("change_types", [])
    }
