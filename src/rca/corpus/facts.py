"""Deterministic, explicitly synthetic scenario cards; not measurements from live telemetry."""

import hashlib
import random
from dataclasses import dataclass
from datetime import date, timedelta

from rca.core.spec import Spec

SEED = 61026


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
    why: str
    ruled_out: str
    corrective_action: str
    decoy: str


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
    result = []
    for index, (kind, selected) in enumerate(labels):
        when = (first + timedelta(days=rng.randrange((last - first).days + 1))).isoformat()
        category = rng.choice(list(spec.shop.mix.category))
        device = rng.choice(list(spec.shop.mix.device))
        query = rng.choice(list(spec.shop.mix.query))
        magnitude = rng.randint(round(settings.magnitude_min * 100), round(settings.magnitude_max * 100))
        if "traffic_mix" in selected:
            magnitude = min(magnitude, round(settings.traffic_mix_magnitude_max * 100))
        baseline = rng.randint(75, 115) / 10
        after = round(baseline * (100 - magnitude) / 100, 2)
        lead = selected[0] if selected else "unattributed"
        stage = {
            "ranking": "click_share",
            "latency": "click_share",
            "inventory": "cart_per_click",
            "price_promo": "cart_per_click",
            "traffic_mix": "mix_share",
            "delivery_fee": "checkout_start",
            "payment_failure": "checkout_completion",
        }.get(lead, "observed_rate")
        facts = {
            "baseline_rate": f"{baseline:.1f}",
            "observed_rate": f"{after:.2f}",
            "change_percent": str(magnitude),
            "detect_minutes": str(rng.randint(15, 135)),
            "stage": stage,
            "setting": _setting(spec, lead, rng),
        }
        why = {
            "ranking": "a relevance setting shipped without a canary and less useful results reached shoppers",
            "inventory": "a feed update failed and stale availability flags were served",
            "traffic_mix": "a campaign brought in a different population while within-segment rates stayed stable",
            "price_promo": "a price or promotion schedule changed before the decline",
            "latency": "a search deployment increased request time and shoppers abandoned the results",
            "delivery_fee": "a shipping policy increased the cost shown before checkout",
            "payment_failure": "the primary payment route rejected attempts while backup capacity remained available",
            "unattributed": "the available evidence did not identify a supported catalog mechanism",
        }[lead]
        other = rng.choice([name for name in causes if name not in selected])
        result.append(
            Card(
                f"inc-{index + 1:04d}",
                when,
                kind,
                selected,
                (category,),
                (device,),
                (query,),
                (f"RC-{low + index}",),
                "no_confirmed_drop" if kind == "transient" else "inconclusive" if kind == "inconclusive" else "resolved",
                "critical" if magnitude >= 35 else "major" if magnitude >= 20 else "minor",
                facts,
                why,
                f"{other}: its expected stage or aligned change was absent in this scenario",
                "monitor recovery; do not intervene"
                if kind == "transient"
                else "request additional evidence; do not execute a catalog action"
                if kind == "inconclusive"
                else spec.causes.cause[lead].action or "document the shifted campaign audience; no shop rollback",
                f"A suspected {other} change was checked but did not explain the aligned stage",
            )
        )
    return result


def _setting(spec: Spec, cause: str, rng: random.Random) -> str:
    if cause not in spec.causes.cause:
        return "unknown"
    knob = rng.choice(list(spec.causes.cause[cause].knobs))
    return knob


def spec_hash(spec_dir) -> str:
    digest = hashlib.sha256()
    for path in sorted(spec_dir.rglob("*.toml")):
        digest.update(path.relative_to(spec_dir).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()
