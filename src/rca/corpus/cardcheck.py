"""Validate LLM-written card facts against the spec, never against another model.

Every rule is derived from ``spec/thresholds.toml`` (numeric tests per signal), ``spec/causes.toml`` (which signals a
cause owns, which can contradict, which are critical) and ``spec/changes.toml`` (change types).
"""

from rca.core.spec import Spec
from rca.corpus import rules
from rca.corpus.cardhints import decoy_minutes_range, drop_stage, hint_errors, reported_drops, tests_for
from rca.corpus.cardschema import LlmFacts, Reading, RuledOut
from rca.corpus.facts import Card

# The spec words these two supports tests as "A, or B": any one group of measures passing is enough.
ANY_OF = {
    "price.change_in_data": (("price_rise",), ("coverage_drop",)),
    "latency.percentiles_rise": (("p95_ratio",), ("timeout_ratio", "timeout_rate")),
}
MIN_SUPPORTS = {"single": 2, "false_lead": 2, "multi": 1}  # per named cause; multi is shorter to fit the record budget
HEADLINE_TOLERANCE = 0.02
# A change log shows entries, not verdicts or timing; such words in a decoy's text contradict the spec's timing rule or editorialise.
NON_NEUTRAL_LOG_WORDS = ("no issue", "no impact", "no measurable", "successful", "harmless", "false lead", "incident window", "same day", "during the incident")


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


def _headline_errors(card: Card, reading: Reading, owner: dict[str, str], spec: Spec) -> list[str]:
    """A supporting stage-drop reading must sit on a stage the card reports and agree with that stage's change."""
    stage = drop_stage(reading.id, owner[reading.id], spec)
    if reading.status != "supports" or stage is None or "drop" not in reading.measures:
        return []
    reported = reported_drops(card)
    if stage not in reported:
        return [f"{reading.id}: reports a drop at {stage}, but the card's footprint is at {sorted(reported)}; use status 'missing' for it"]
    if abs(reading.measures["drop"] - reported[stage]) > HEADLINE_TOLERANCE:
        return [f"{reading.id}: drop {reading.measures['drop']} disagrees with the card's {stage} change of {reported[stage]}"]
    return []


def _ruled_out_errors(card: Card, facts: LlmFacts, spec: Spec) -> list[str]:
    ruled = facts.ruled_out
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
            log_types = spec.thresholds.signals.get(item.signal_id, {}).get("change_types", [])
            if facts.decoy is not None and facts.decoy.change_type in log_types:
                errors.append(f"ruled_out {item.cause}: {item.signal_id} cannot say 'no such change' when the decoy is a {facts.decoy.change_type}; use another of its signals")
    if card.other and card.other not in {item.cause for item in ruled}:
        errors.append(f"ruled_out must include {card.other}")
    return errors


def _contradictable(signal_id: str, spec: Spec) -> bool:
    return any(s.id == signal_id and s.contradicts for body in spec.causes.cause.values() for s in body.signals)


def _decoy_errors(card: Card, facts: LlmFacts, spec: Spec) -> list[str]:
    if card.kind != "false_lead":
        return [] if facts.decoy is None else [f"{card.kind} cards have no decoy"]
    decoy = facts.decoy
    if decoy is None:
        return ["false_lead cards need a decoy change"]
    errors = []
    if decoy.change_type not in spec.changes.types.all:
        return [f"decoy change_type {decoy.change_type!r} is not a spec change type"]
    allowed = rules.blamed_change_types(spec, card.other)
    if decoy.change_type not in allowed:
        errors.append(f"decoy must be a {sorted(allowed)} change (the kind {card.other} would be blamed for), got {decoy.change_type!r}")
    low, high = decoy_minutes_range(spec)
    if not low <= decoy.minutes_before_onset <= high:
        errors.append(f"decoy minutes_before_onset must be {low}..{high} (outside the alignment window), got {decoy.minutes_before_onset}")
    if any(word in decoy.text.lower() for word in NON_NEUTRAL_LOG_WORDS):
        errors.append("decoy text must be a neutral change-log entry: no verdict about impact and no timing words")
    return errors


def validate(card: Card, facts: LlmFacts, spec: Spec) -> list[str]:
    """Return every way the facts contradict the spec; an empty list means the card may go to review."""
    errors = _signal_errors(card, facts, spec) + _ruled_out_errors(card, facts, spec) + _decoy_errors(card, facts, spec)
    return errors + (hint_errors(card, facts, spec) if not errors else [])  # hints only matter once the card is otherwise valid
