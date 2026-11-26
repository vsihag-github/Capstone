"""Validate LLM-written card facts against the spec, never against another model.

Every rule is derived from ``spec/thresholds.toml`` (numeric tests per signal), ``spec/causes.toml`` (which signals a
cause owns, which can contradict, which are critical) and ``spec/changes.toml`` (change types).
"""

from rca.core.spec import Spec
from rca.corpus import rules
from rca.corpus.cardschema import LlmFacts, Reading, RuledOut
from rca.corpus.facts import Card

# The spec words these two supports tests as "A, or B": any one group of measures passing is enough.
ANY_OF = {
    "price.change_in_data": (("price_rise",), ("coverage_drop",)),
    "latency.percentiles_rise": (("p95_ratio",), ("timeout_ratio", "timeout_rate")),
}
MIN_SUPPORTS = {"single": 2, "false_lead": 2, "multi": 1}  # per named cause; multi is shorter to fit the record budget
HEADLINE_TOLERANCE = 0.02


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


def _passes(measures: dict[str, float], name: str, operator: str, limit: float) -> bool:
    value = measures.get(name)
    return value is not None and (value >= limit if operator == ">=" else value <= limit)


def _reading_errors(signal_id: str, status: str, measures: dict, logged: str | None, spec: Spec) -> list[str]:
    thresholds = spec.thresholds.signals.get(signal_id)
    if thresholds is None:
        return [f"{signal_id}: unknown signal"]
    if status == "missing":
        return []
    if "change_types" in thresholds:  # log-based: supports needs a change of that type, contradicts needs none
        types = thresholds["change_types"]
        if status == "supports":
            return [] if logged in types else [f"{signal_id}: supports needs logged_change in {types}, got {logged!r}"]
        return [] if logged is None else [f"{signal_id}: contradicts needs no logged change, got {logged!r}"]
    tests = tests_for(thresholds, status)
    if not tests:
        return [f"{signal_id}: the spec defines no numeric test for status {status!r}"]
    if status == "supports" and signal_id in ANY_OF:
        shared = {name: test for name, test in tests.items() if not any(name in group for group in ANY_OF[signal_id])}
        groups = [{name: tests[name] for name in group if name in tests} for group in ANY_OF[signal_id]]
        if not any(all(_passes(measures, n, *t) for n, t in group.items()) for group in groups):
            return [f"{signal_id}: no supporting test passes (need one of {ANY_OF[signal_id]})"]
        tests = shared
    return [
        f"{signal_id}: {name} {operator} {limit} required for {status}, got {measures.get(name)}"
        for name, (operator, limit) in tests.items()
        if not _passes(measures, name, operator, limit)
    ]


def _owner(spec: Spec) -> dict[str, str]:
    return {s.id: cause for cause, body in spec.causes.cause.items() for s in body.signals}


def _signal_errors(card: Card, facts: LlmFacts, spec: Spec) -> list[str]:
    errors, owner = [], _owner(spec)
    if card.kind == "transient":
        return [] if not facts.signals else ["transient cards must carry no signal readings"]
    seen = set()
    for reading in facts.signals:
        if reading.id in seen:
            errors.append(f"{reading.id}: duplicate reading")
        seen.add(reading.id)
        if owner.get(reading.id) not in card.causes and card.kind != "inconclusive":
            errors.append(
                f"{reading.id}: belongs to {owner.get(reading.id)}, not to {list(card.causes)}; 'signals' may only use "
                f"signals of the confirmed causes (the ruled-out cause's signal goes in 'ruled_out')"
            )
            continue
        if reading.id.startswith("text."):
            errors.append(f"{reading.id}: text signals are not modelled on cards")
            continue
        if card.kind != "inconclusive" and reading.status == "contradicts":
            errors.append(f"{reading.id}: a confirmed cause cannot be contradicted")
        if card.kind == "inconclusive" and reading.status == "supports":
            errors.append(f"{reading.id}: an inconclusive record cannot have a supporting signal")
        errors += _reading_errors(reading.id, reading.status, reading.measures, reading.logged_change, spec)
        errors += _headline_errors(card, reading, owner, spec)
    if card.kind == "inconclusive":
        return errors
    for cause in card.causes:
        supports = [r for r in facts.signals if owner.get(r.id) == cause and r.status == "supports"]
        if len(supports) < MIN_SUPPORTS[card.kind]:
            errors.append(f"{cause}: needs at least {MIN_SUPPORTS[card.kind]} supporting readings, has {len(supports)}")
        for signal in spec.causes.cause[cause].signals:
            if signal.critical and not signal.id.startswith("text.") and signal.id not in seen:
                errors.append(f"{signal.id}: critical signal has no reading")
    return errors


def _drop_stage(signal_id: str, cause: str, spec: Spec) -> str | None:
    """The funnel stage a stage-drop signal watches, or None for signals that are not stage drops."""
    if signal_id.endswith("click_share_drop"):
        return "click_share"
    if signal_id.endswith("cart_per_click_drop"):
        return "cart_per_click"
    if signal_id.endswith("stage_signature"):
        return next(iter(rules.valid_stages(spec, cause)))  # delivery_fee and payment_failure each have one home stage
    return None


def _headline_errors(card: Card, reading: Reading, owner: dict[str, str], spec: Spec) -> list[str]:
    """A supporting stage-drop reading must sit on a stage the card reports and agree with that stage's change."""
    stage = _drop_stage(reading.id, owner[reading.id], spec)
    if reading.status != "supports" or stage is None or "drop" not in reading.measures:
        return []
    facts = card.facts
    reported = {facts["stage"]: facts["change_percent"]}
    if "second_stage" in facts:
        reported[facts["second_stage"]] = facts["second_change_percent"]
    if stage not in reported:
        return [f"{reading.id}: reports a drop at {stage}, but the card's footprint is at {sorted(reported)}"]
    headline = int(reported[stage]) / 100
    if abs(reading.measures["drop"] - headline) > HEADLINE_TOLERANCE:
        return [f"{reading.id}: drop {reading.measures['drop']} disagrees with the card's {stage} change of {headline}"]
    return []


def _ruled_out_errors(card: Card, ruled: list[RuledOut], spec: Spec) -> list[str]:
    if card.kind == "transient":
        return [] if not ruled else ["transient cards rule nothing out"]
    if not ruled:
        return [f"{card.kind} cards must rule out {card.other}"]
    owner, errors = _owner(spec), []
    for item in ruled:
        if item.cause in card.causes or item.cause not in spec.causes.cause:
            errors.append(f"ruled_out {item.cause}: must be a catalog cause the record does not name")
        elif owner.get(item.signal_id) != item.cause:
            errors.append(f"ruled_out {item.cause}: {item.signal_id} is not one of its signals")
        elif not _contradictable(item.signal_id, spec):
            errors.append(f"ruled_out {item.cause}: {item.signal_id} can never contradict a cause")
        else:
            errors += _reading_errors(item.signal_id, "contradicts", item.measures, item.logged_change, spec)
    if card.other and card.other not in {item.cause for item in ruled}:
        errors.append(f"ruled_out must include {card.other}")
    return errors


def _contradictable(signal_id: str, spec: Spec) -> bool:
    return any(s.id == signal_id and s.contradicts for body in spec.causes.cause.values() for s in body.signals)


def _decoy_errors(card: Card, facts: LlmFacts, spec: Spec) -> list[str]:
    if card.kind != "false_lead":
        return [] if facts.decoy is None else [f"{card.kind} cards have no decoy"]
    if facts.decoy is None:
        return ["false_lead cards need a decoy change"]
    allowed = {
        change_type
        for signal in spec.causes.cause[card.other].signals
        for change_type in spec.thresholds.signals.get(signal.id, {}).get("change_types", [])
    }
    if facts.decoy.change_type not in spec.changes.types.all:
        return [f"decoy change_type {facts.decoy.change_type!r} is not a spec change type"]
    if allowed and facts.decoy.change_type not in allowed:
        return [f"decoy must be a {sorted(allowed)} change (the kind {card.other} would blame), got {facts.decoy.change_type!r}"]
    return []


def validate(card: Card, facts: LlmFacts, spec: Spec) -> list[str]:
    """Return every way the facts contradict the spec; an empty list means the card may go to review."""
    return _signal_errors(card, facts, spec) + _ruled_out_errors(card, facts.ruled_out, spec) + _decoy_errors(card, facts, spec)
