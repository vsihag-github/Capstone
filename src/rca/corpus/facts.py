"""Deterministic, explicitly synthetic scenario cards; not measurements from live telemetry.

Every derived value (stage, baseline, drop range, severity, action) comes from the spec via ``rules`` so a card cannot
contradict the cause it names (corpus/AUDIT_GUIDELINES.md, rules G1-G6 and G11).
"""

import hashlib
import random
from dataclasses import dataclass
from datetime import date, timedelta

from rca.core.spec import Spec
from rca.corpus import rules

SEED = 61026
FLAVORS = ("outside_catalog", "missing_evidence")  # the two ways an incident ends inconclusive (spec/documents.toml)
TRANSIENT_ACTION = "monitor recovery; do not intervene"
INCONCLUSIVE_ACTION = "request additional evidence; do not execute a catalog action"


@dataclass(frozen=True)
class Card:
    id: str
    date: str
    kind: str
    causes: tuple[str, ...]
    categories: tuple[str, ...]
    devices: tuple[str, ...]
    query_types: tuple[str, ...]
    change_ids: tuple[str, ...]
    outcome: str
    severity: str
    facts: dict[str, str]
    corrective_action: str
    other: str  # a catalog cause that was checked and ruled out; empty when the record has nothing to rule out
    flavor: str  # inconclusive records only: which of FLAVORS applies


def _fit(value: int, low: int, high: int) -> int:
    """Keep an already-valid draw untouched; fold an out-of-range one back into range deterministically."""
    return value if low <= value <= high else low + (value - low) % (high - low + 1)


def _figures(spec: Spec, stage: str, percent: int, rng: random.Random) -> tuple[str, str]:
    baseline = round(rules.stage_baseline_percent(spec, stage) * rng.uniform(0.92, 1.08), 1)
    return f"{baseline:.1f}", f"{round(baseline * (100 - percent) / 100, 2):.2f}"


def _action(spec: Spec, cause: str) -> str:
    return spec.causes.cause[cause].action or rules.TRAFFIC_MIX_NOTE


def cards(spec: Spec) -> list[Card]:
    """Draw a disjoint planned mix from a fixed seed and spec-defined date/id ranges."""
    rng = random.Random(SEED)
    settings = spec.documents.corpus
    causes = list(spec.causes.cause)
    mix = settings.mix
    labels = [("single", (cause,)) for cause in causes for _ in range(mix.single_cause_per_cause)]
    pairs = [("multi", tuple(sorted(rng.sample(causes, 2)))) for _ in range(mix.multi_cause)]
    pairs[:2] = [("multi", ("delivery_fee", "price_promo")), ("multi", ("payment_failure", "delivery_fee"))]
    labels += pairs + [("inconclusive", ())] * mix.inconclusive
    labels += [("transient", ())] * mix.transient_dip
    labels += [("false_lead", (causes[i % len(causes)],)) for i in range(mix.false_lead)]
    if len(labels) != settings.scripted_records:
        raise ValueError("scripted mix does not match planned count")
    rng.shuffle(labels)
    first, last = map(date.fromisoformat, (settings.date_start, settings.date_end))
    low, high = settings.change_ids["scripted"]
    if len(labels) > high - low + 1:
        raise ValueError("scripted change-id range exhausted")
    corpus_cap = round(settings.magnitude_max * 100)
    result = []
    for index, (kind, selected) in enumerate(labels):
        # These draws keep their original order so dates, slices, detection lag and settings stay stable across regeneration.
        when = (first + timedelta(days=rng.randrange((last - first).days + 1))).isoformat()
        category = rng.choice(list(spec.shop.mix.category))
        device = rng.choice(list(spec.shop.mix.device))
        query = rng.choice(list(spec.shop.mix.query))
        raw_percent = rng.randint(round(settings.magnitude_min * 100), corpus_cap)
        rng.randint(75, 115)  # legacy baseline draw, unused: baselines now follow the named stage's real scale
        detect = rng.randint(15, 135)
        setting = rng.choice(list(spec.causes.cause[selected[0]].knobs)) if selected else "none"
        other = rng.choice([name for name in causes if name not in selected])
        own = random.Random(f"{SEED}:{index}")  # new decisions get their own stream so they cannot shift the ones above
        if kind == "false_lead" and not rules.blamed_change_types(spec, other):
            # a false lead is a harmless *change* suspected first; a cause with no change-based signal (payment_failure) has none
            other = own.choice([name for name in causes if name not in selected and rules.blamed_change_types(spec, name)])
        legs = [(selected[0], setting)] if selected else []
        if len(selected) == 2:
            legs.append((selected[1], own.choice(list(spec.causes.cause[selected[1]].knobs))))
        slice_ = {"devices": device, "query_types": query}
        for _, knob in legs:  # a campaign that pulled in Android sessions cannot have been observed on an iOS slice
            if knob in rules.KNOB_SLICE:
                field, value = rules.KNOB_SLICE[knob]
                slice_[field] = value
        stages = [rules.cause_stage(spec, cause, knob) for cause, knob in legs] or [rules.NO_STAGE]
        caps = [rules.cause_cap(spec, cause) for cause, _ in legs] or [corpus_cap]
        shared = len(stages) == 2 and stages[0] == stages[1]
        if kind == "transient":
            percents = [_fit(raw_percent, 10, rules.TRANSIENT_MAX_PERCENT)]
        elif shared:
            percents = [_fit(raw_percent, 10, max(caps))]
        else:
            percents = [_fit(raw_percent, 10, caps[0])]
            if len(stages) == 2:
                percents.append(own.randint(10, max(10, min(caps[1], percents[0]))))
        baseline, observed = _figures(spec, stages[0], percents[0], own)
        facts = {
            "baseline_rate": baseline,
            "observed_rate": observed,
            "change_percent": str(percents[0]),
            "detect_minutes": str(detect),
            "stage": stages[0],
            "setting": setting,
        }
        if len(stages) == 2 and not shared:
            second_baseline, second_observed = _figures(spec, stages[1], percents[1], own)
            facts |= {
                "second_baseline_rate": second_baseline,
                "second_observed_rate": second_observed,
                "second_change_percent": str(percents[1]),
                "second_stage": stages[1],
                "second_setting": legs[1][1],
            }
        outcome = "no_confirmed_drop" if kind == "transient" else "inconclusive" if kind == "inconclusive" else "resolved"
        action = (
            TRANSIENT_ACTION
            if kind == "transient"
            else INCONCLUSIVE_ACTION
            if kind == "inconclusive"
            else " then ".join(_action(spec, cause) for cause, _ in legs)
        )
        result.append(
            Card(
                f"inc-{index + 1:04d}",
                when,
                kind,
                selected,
                (category,),
                (slice_["devices"],),
                (slice_["query_types"],),
                (f"RC-{low + index}",),
                outcome,
                "minor" if kind == "transient" else rules.severity_for(max(percents)),
                facts,
                action,
                "" if kind == "transient" else other,
                own.choice(FLAVORS) if kind == "inconclusive" else "",
            )
        )
    return result


def spec_hash(spec_dir) -> str:
    digest = hashlib.sha256()
    for path in sorted(spec_dir.rglob("*.toml")):
        digest.update(path.relative_to(spec_dir).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()
