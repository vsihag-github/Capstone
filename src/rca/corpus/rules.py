"""Spec-derived facts about incidents, shared by the record generator and the audit so neither can drift from the other.

Everything here is read from `spec/` (stage baselines, which stage each cause moves, how large an effect each cause can reach,
how fast the detector catches a drop). Nothing is a free-standing number except the detector-timing fit, whose source is named.
"""

import re
import tomllib
from pathlib import Path

from rca.core.spec import REPO_ROOT, Spec

KPI_STAGE = "observed_rate"  # the whole-shop (or slice) search-to-cart KPI; also the stage of cases with no attributed cause
STAGE_OF_HOME = {  # spec stage name -> the stage name used in a record's facts
    "click": "click_share",
    "add_to_cart": "cart_per_click",
    "checkout_start": "checkout_start",
    "checkout_completion": "checkout_completion",
}
PROMO_CODE_KNOBS = {"promo_code_order_share", "promo_code_leave_share"}  # price_promo: an expired code fails at checkout


def stage_baselines(spec_dir: Path = REPO_ROOT / "spec") -> dict[str, float]:
    """Baseline value of each stage as a percentage, from spec/shop.toml."""
    scale = tomllib.loads((spec_dir / "shop.toml").read_text(encoding="utf-8"))["scale"]
    return {
        "click_share": scale["click_share"] * 100,
        "cart_per_click": scale["cart_per_click"] * 100,
        "checkout_start": scale["checkout_start_share"] * 100,
        "checkout_completion": scale["checkout_completion_share"] * 100,
        KPI_STAGE: scale["click_share"] * scale["cart_per_click"] * 100,
    }


def cause_stage(spec: Spec, cause: str, setting: str | None = None) -> str:
    """The one stage a cause moves in a record: promo-code expiry shows at checkout completion, other price changes at cart."""
    if cause == "traffic_mix":
        return KPI_STAGE  # a mix shift moves the KPI with no break inside any segment (spec/causes.toml)
    homes = [STAGE_OF_HOME[stage] for stage in spec.causes.cause[cause].home_stages]
    if cause == "price_promo":
        return "checkout_completion" if setting in PROMO_CODE_KNOBS else "cart_per_click"
    return homes[0]


def cause_stages(spec: Spec, cause: str) -> set[str]:
    """Every stage a cause can move (used to check that a 'ruled out' cause really was ruled out)."""
    if cause == "traffic_mix":
        return {KPI_STAGE}
    return {STAGE_OF_HOME[stage] for stage in spec.causes.cause[cause].home_stages}


def reachable(spec: Spec, cause: str) -> tuple[float, float]:
    """Smallest and largest relative fall (percent) the cause can produce, from its spec text ('10 to 40%', 'Up to about 27%')."""
    text = spec.causes.cause[cause].reachable_kpi_drop
    numbers = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", text)]
    if " to " in text and len(numbers) >= 2:
        return numbers[0], numbers[1]
    return 10.0, numbers[0] if numbers else 50.0


def traffic_share(spec: Spec, categories: tuple[str, ...]) -> float:
    return sum(spec.shop.mix.category[c] for c in categories)


def expected_detect_minutes(spec: Spec, stage: str, change: float, categories: tuple[str, ...]) -> float:
    """Minutes from onset to alert, fitted to the tuned detector (docs/detector-tuning.md; includes the 5-minute finality wait).

    Whole shop, KPI/click/cart stages: 20/30/50% falls alert in 15/12/10 minutes -> 7 + 160/change.
    One category takes longer in proportion to its small traffic share: apparel (25%) 41/24/16 and toys (10%) 79/45/27 minutes for
    20/30/50% -> multiply the second term by 0.9/share + 0.1.
    Stage monitors (whole shop only): checkout start 33/14/10/7 and completion 25/11/8/6 minutes for 10/20/30/50% falls.
    """
    if stage == "checkout_start":
        return 0.5 + 325 / change
    if stage == "checkout_completion":
        return 1.25 + 237.5 / change
    share = max(traffic_share(spec, categories), 0.05)
    return 7 + (160 / change) * (0.9 / share + 0.1)
