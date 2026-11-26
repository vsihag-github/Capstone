"""Spec-derived numeric tests, and code-sampled target values for the numbers an LLM writes on a card.

Left alone, a model collapses to one round number per signal (every payment card said ratio 2.5). So code draws a
spec-valid target for each measure from a seeded stream and the model must stay near it; the spec thresholds still decide
whether a reading is valid.
"""

import random

from rca.core.spec import Spec
from rca.corpus import rules
from rca.corpus.cardschema import LlmFacts
from rca.corpus.facts import Card

HINT_TOLERANCE = 0.25  # relative; lets the model round, not invent a different value
HINT_ABS_SLACK = 0.005
DECOY_MARGIN_MINUTES = 30  # keep sampled decoy times clear of both edges of the allowed range


def tests_for(thresholds: dict, status: str) -> dict[str, tuple[str, float]]:
    """Measure name -> (operator, limit) for the numeric tests that apply to this status."""
    tests = {}
    for key, limit in thresholds.items():
        if isinstance(limit, bool) or not isinstance(limit, int | float):
            continue
        if status == "supports":
            if key.startswith("supports_min_"):
                tests[key.removeprefix("supports_min_")] = (">=", limit)
            elif key.startswith("supports_max_"):
                tests[key.removeprefix("supports_max_")] = ("<=", limit)
            elif key == "p_value_max":
                tests["p_value"] = ("<=", limit)
            elif key.endswith("_within"):
                tests[key] = ("<=", limit)
        elif status == "contradicts":
            if key.startswith("contradicts_max_"):
                tests[key.removeprefix("contradicts_max_")] = ("<=", limit)
            elif key.startswith("contradicts_min_"):
                tests[key.removeprefix("contradicts_min_")] = (">=", limit)
    return tests

def drop_stage(signal_id: str, cause: str, spec: Spec) -> str | None:
    """The funnel stage a stage-drop signal watches, or None for signals that are not stage drops."""
    if signal_id.endswith("click_share_drop"):
        return "click_share"
    if signal_id.endswith("cart_per_click_drop"):
        return "cart_per_click"
    if signal_id.endswith("stage_signature"):
        return next(iter(rules.valid_stages(spec, cause)))  # delivery_fee and payment_failure each have one home stage
    return None


def reported_drops(card: Card) -> dict[str, float]:
    """Stage -> relative drop (a fraction) for every stage the card reports."""
    facts = card.facts
    rows = {facts["stage"]: int(facts["change_percent"]) / 100}
    if "second_stage" in facts:
        rows[facts["second_stage"]] = int(facts["second_change_percent"]) / 100
    return rows


def decoy_minutes_range(spec: Spec) -> tuple[int, int]:
    """A decoy sits outside the alignment window (at least decoy_min_minutes_before) but inside the contradiction look-back."""
    return spec.generator.common.decoy_min_minutes_before, spec.thresholds.alignment.contradict_lookback_hours * 60


def _two_sig(value: float) -> float:
    return float(f"{value:.2g}")


def _draw(rng: random.Random, name: str, operator: str, limit: float) -> float:
    """A spec-valid value that is also physically possible: ratios are at least 1 (times baseline), shares at most 1."""
    if name == "p_value":
        return _two_sig(limit * 10 ** rng.uniform(-2.2, -0.15))
    if name.endswith("ratio") and operator == "<=":  # two decimals: two significant figures is too coarse next to 1.0
        return round(1 + (limit - 1) * rng.uniform(0.15, 0.85), 2) if limit > 1 else limit
    if name.endswith("share") and operator == ">=":
        return _two_sig(limit + (1 - limit) * rng.uniform(0.15, 0.75))
    if operator == ">=":
        value = limit * rng.uniform(1.2, 2.5) if limit > 0 else rng.uniform(0.01, 0.05)
    else:
        value = limit * rng.uniform(0.2, 0.8)
    return _two_sig(min(value, 0.99) if name.endswith(("share", "drop")) else value)


def _signals(spec: Spec, cause: str) -> list:
    return [s for s in spec.causes.cause[cause].signals if not s.id.startswith("text.")]


def value_hints(card: Card, spec: Spec) -> tuple[dict[str, dict[str, float]], list[str]]:
    """Target values per signal id, plus the confirmed-cause signals that cannot apply (their stage is not reported)."""
    rng = random.Random(f"hints:{card.id}")
    drops, hints, not_applicable = reported_drops(card), {}, []
    for cause in card.causes:
        for signal in _signals(spec, cause):
            stage = drop_stage(signal.id, cause, spec)
            if stage is not None and stage not in drops:
                not_applicable.append(signal.id)
                continue
            thresholds = spec.thresholds.signals.get(signal.id, {})
            values = {name: _draw(rng, name, op, lim) for name, (op, lim) in tests_for(thresholds, "supports").items()}
            if stage is not None and "drop" in values:
                values["drop"] = drops[stage]
            if values:
                hints[signal.id] = values
    if card.other:
        for signal in _signals(spec, card.other):
            thresholds = spec.thresholds.signals.get(signal.id, {})
            values = {name: _draw(rng, name, op, lim) for name, (op, lim) in tests_for(thresholds, "contradicts").items()}
            if signal.contradicts and values:
                hints[signal.id] = values
    return hints, not_applicable


def decoy_minutes_hint(card: Card, spec: Spec) -> int:
    low, high = decoy_minutes_range(spec)
    return random.Random(f"decoy:{card.id}").randint(low + DECOY_MARGIN_MINUTES, high - DECOY_MARGIN_MINUTES)


def _far(value: float, target: float) -> bool:
    return abs(value - target) > max(abs(target) * HINT_TOLERANCE, HINT_ABS_SLACK)


def hint_errors(card: Card, facts: LlmFacts, spec: Spec) -> list[str]:
    """Every measure must stay near the target value the task gave for it."""
    hints, _ = value_hints(card, spec)
    items = [(r.id, r.measures) for r in facts.signals] + [(r.signal_id, r.measures) for r in facts.ruled_out]
    return [
        f"{signal_id}: {name}={value} is far from the target value {hints[signal_id][name]} given in value_hints (use that value)"
        for signal_id, measures in items
        for name, value in measures.items()
        if name in hints.get(signal_id, {}) and _far(value, hints[signal_id][name])
    ]
