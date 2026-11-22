"""Deterministic, explicitly synthetic scenario cards; not measurements from live telemetry.

Every card is built so that its numbers, slice, setting, stage, decoy and corrective action agree with the specification
(`rca.corpus.rules`): the baseline is the baseline of the stage the card names, the effect size is one the cause can reach, the
slice is one the cause can have, the "ruled out" cause does not move the stage that fell, and each cause carries its own action.
`rca.corpus.audit` re-checks all of this on the written records.
"""

import hashlib
import random
from dataclasses import dataclass
from datetime import date, timedelta

from rca.core.spec import Spec
from rca.corpus.rules import (
    KPI_STAGE,
    cause_stage,
    cause_stages,
    expected_detect_minutes,
    reachable,
    stage_baselines,
)

SEED = 61026
UNKNOWN_KINDS = ("outside_catalog", "evidence_missing", "evidence_conflicting")
NO_ACTION_TEXT = "document the shifted campaign audience; no shop rollback"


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
    why: (
        str  # the reason analysis: what happened and why it moved the stage (one clause per cause, joined for a multi-cause card)
    )
    ruled_out: str
    corrective_action: str
    decoy: str


def _subset(rng: random.Random, values: tuple[str, ...], size: int) -> tuple[str, ...]:
    chosen = set(rng.sample(list(values), size))
    return tuple(v for v in values if v in chosen)


def _setting(spec: Spec, cause: str, rng: random.Random) -> str:
    if cause == "ranking":
        return rng.choice(list(spec.ranker.settings))  # an actual ranker setting, not the placeholder knob name
    return rng.choice(list(spec.causes.cause[cause].knobs))


def _categories(spec: Spec, cause: str, setting: str, rng: random.Random) -> tuple[str, ...]:
    """Where the cause acts: the shop, or the categories it can be confined to (spec/causes.toml mechanisms and knobs)."""
    every = tuple(spec.shop.mix.category)
    if cause == "ranking":
        if setting.startswith("category_boost_"):
            return (setting.removeprefix("category_boost_"),)  # a boost for one category only touches that category
        return every if rng.random() < 0.6 else _subset(rng, every, rng.choice((1, 2)))
    if cause == "inventory":
        return _subset(rng, every, rng.choice((1, 2)))
    if cause == "price_promo":
        return every if setting.startswith("promo_code") else _subset(rng, every, rng.choice((1, 2)))
    return every  # latency, delivery fee, payment route and a campaign act on the whole shop


def _magnitude(spec: Spec, rng: random.Random, cause: str) -> int:
    corpus = spec.documents.corpus
    low, high = reachable(spec, cause)
    return rng.randint(max(round(corpus.magnitude_min * 100), round(low)), min(round(corpus.magnitude_max * 100), round(high)))


def _rates(rng: random.Random, baseline_pct: float, change: int) -> tuple[str, str]:
    baseline = round(baseline_pct * rng.uniform(0.95, 1.05), 1)
    return f"{baseline:.1f}", f"{baseline * (100 - change) / 100:.2f}"


def _detect(spec: Spec, rng: random.Random, stage: str, change: int, categories: tuple[str, ...]) -> str:
    return str(max(5, round(expected_detect_minutes(spec, stage, change, categories) * rng.uniform(0.85, 1.25))))


def _decoy(spec: Spec, rng: random.Random, selected: tuple[str, ...], fell: set[str]) -> str:
    """A cause that was suspected and truly ruled out: it is not selected and does not move any stage that fell."""
    pool = [c for c in spec.causes.cause if c not in selected and not (cause_stages(spec, c) & fell)]
    return rng.choice(pool)


def _pair(spec: Spec, rng: random.Random, forced: tuple[str, str] | None) -> tuple[tuple[str, str], tuple[str, str]]:
    """Two causes that move different stages (so each has its own footprint), with a setting for each."""
    causes = list(spec.causes.cause)
    while True:
        pair = tuple(sorted(forced or rng.sample(causes, 2)))
        settings = (_setting(spec, pair[0], rng), _setting(spec, pair[1], rng))
        stages = (cause_stage(spec, pair[0], settings[0]), cause_stage(spec, pair[1], settings[1]))
        # The KPI is click share x add-to-cart per click, so a click- or cart-stage fall cannot sit beside a smaller KPI fall.
        # A traffic-mix cause (a KPI fall) therefore only pairs with causes that act after the cart.
        kpi_clash = KPI_STAGE in stages and (set(stages) & {"click_share", "cart_per_click"})
        if stages[0] != stages[1] and not kpi_clash:
            return pair, settings


def cards(spec: Spec) -> list[Card]:
    """Draw a planned mix from a fixed seed and spec-defined date/id ranges."""
    rng = random.Random(SEED)
    settings_ = spec.documents.corpus
    causes = list(spec.causes.cause)
    mix = settings_.mix
    base = stage_baselines()
    every_cat, every_dev, every_qry = tuple(spec.shop.mix.category), tuple(spec.shop.mix.device), tuple(spec.shop.mix.query)

    labels: list[tuple[str, tuple[str, ...], tuple[str, str] | None]] = [
        ("single", (cause,), None) for cause in causes for _ in range(mix.single_cause_per_cause)
    ]
    forced = [("delivery_fee", "price_promo"), ("payment_failure", "delivery_fee")]
    labels += [("multi", (), forced[i] if i < len(forced) else None) for i in range(mix.multi_cause)]
    labels += [("inconclusive", (), None)] * mix.inconclusive
    labels += [("transient", (), None)] * mix.transient_dip
    labels += [("false_lead", (causes[i % len(causes)],), None) for i in range(mix.false_lead)]
    if len(labels) != settings_.scripted_records:
        raise ValueError("scripted mix does not match planned count")
    rng.shuffle(labels)
    unknown_cycle = [UNKNOWN_KINDS[i % len(UNKNOWN_KINDS)] for i in range(mix.inconclusive)]
    rng.shuffle(unknown_cycle)

    first, last = map(date.fromisoformat, (settings_.date_start, settings_.date_end))
    low_id, high_id = settings_.change_ids["scripted"]
    if len(labels) > high_id - low_id + 1:
        raise ValueError("scripted change-id range exhausted")
    result = []
    used: set[tuple] = set()
    for index, (kind, selected, forced_pair) in enumerate(labels):
        when = (first + timedelta(days=rng.randrange((last - first).days + 1))).isoformat()
        facts: dict[str, str] = {}
        categories, devices, queries = every_cat, every_dev, every_qry
        decoy_cause: str

        if kind == "multi":
            selected, picked = _pair(spec, rng, forced_pair)
            lead_setting, second_setting = picked
        elif selected:
            lead_setting, second_setting = _setting(spec, selected[0], rng), ""
        else:
            lead_setting = second_setting = ""

        if selected:
            lead = selected[0]
            stage = cause_stage(spec, lead, lead_setting)
            change = _magnitude(spec, rng, lead)
            categories = _categories(spec, lead, lead_setting, rng)
            if kind == "multi":  # the pair acts together: the slice is where either one acts
                second_categories = _categories(spec, selected[1], second_setting, rng)
                categories = tuple(c for c in every_cat if c in set(categories) | set(second_categories))
            for _ in range(200):  # no two records may share cause, slice, stage, size, setting and baseline
                facts["baseline_rate"], facts["observed_rate"] = _rates(rng, base[stage], change)
                key = (selected, categories, stage, change, lead_setting, facts["baseline_rate"])
                if key not in used:
                    used.add(key)
                    break
            facts.update(change_percent=str(change), detect_minutes=_detect(spec, rng, stage, change, categories))
            facts.update(stage=stage, setting=lead_setting)
            fell = {stage}
            if kind == "multi":
                stage_2 = cause_stage(spec, selected[1], second_setting)
                change_2 = _magnitude(spec, rng, selected[1])
                baseline_2, observed_2 = _rates(rng, base[stage_2], change_2)
                facts.update(stage_2=stage_2, baseline_rate_2=baseline_2, observed_rate_2=observed_2)
                facts.update(change_percent_2=str(change_2), setting_2=second_setting)
                fell.add(stage_2)
            if "traffic_mix" in selected:
                facts["mix_effect_percent"] = str(
                    rng.randint(60, 95)
                )  # spec: the mix effect must carry at least 60% of the change
            decoy_cause = _decoy(spec, rng, selected, fell)
            action = " and ".join(spec.causes.cause[c].action or NO_ACTION_TEXT for c in selected)
        else:
            stage = KPI_STAGE
            fell = {stage}
            change = rng.randint(
                round(settings_.magnitude_min * 100), 35 if kind == "transient" else round(settings_.magnitude_max * 100)
            )
            unknown = unknown_cycle.pop() if kind == "inconclusive" else ""
            if unknown == "outside_catalog":
                devices = (
                    rng.choice(every_dev),
                )  # a front-end break in one app or browser is outside the catalog (spec/causes.toml)
            elif kind == "inconclusive" and rng.random() < 0.5:
                categories = _subset(rng, every_cat, 1)
            for _ in range(200):  # the same uniqueness guarantee as for records with a cause
                facts["baseline_rate"], facts["observed_rate"] = _rates(rng, base[stage], change)
                key = (kind, categories, devices, change, facts["baseline_rate"])
                if key not in used:
                    used.add(key)
                    break
            facts.update(change_percent=str(change), detect_minutes=_detect(spec, rng, stage, change, categories), stage=stage)
            if unknown:
                facts["unknown_kind"] = unknown
            if kind == "transient":
                facts["dip_minutes"] = str(rng.randint(5, 10))
            decoy_cause = _decoy(spec, rng, (), fell)
            action = (
                "monitor recovery; do not intervene"
                if kind == "transient"
                else ("request additional evidence; do not execute a catalog action")
            )

        stages_text = " and ".join(sorted(cause_stages(spec, decoy_cause)))
        result.append(
            Card(
                f"inc-{index + 1:04d}",
                when,
                kind,
                selected,
                categories,
                devices,
                queries,
                (f"RC-{low_id + index}",),
                "no_confirmed_drop" if kind == "transient" else "inconclusive" if kind == "inconclusive" else "resolved",
                "critical" if change >= 35 else "major" if change >= 20 else "minor",
                facts,
                "",  # the reason analysis is written from the cause by rca.corpus.author, not stored twice
                f"{decoy_cause}: its expected stage ({stages_text}) did not move",
                action,
                f"{decoy_cause.replace('_', ' ').capitalize()} was suspected first because of nearby timing",
            )
        )
    return result


def spec_hash(spec_dir) -> str:
    digest = hashlib.sha256()
    for path in sorted(spec_dir.rglob("*.toml")):
        digest.update(path.relative_to(spec_dir).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()
