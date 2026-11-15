"""Text artifacts for an injected incident: the tickets, notes and log lines people and systems write around a fault (step 2).

The templates and the rules for which ones an incident gets are in spec/artifacts.toml. This module only picks and fills them and
decides when they are published. The investigator sees `(id, time, kind, source, text)` and nothing else: the group, the role and
the cause go to the sealed truth, so the scorer can tell a relevant artifact from a decoy.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np

from rca.core.constants import CATEGORIES, DEVICES
from rca.core.spec.documents import Template
from rca.core.spec.incidents import Fault, Incident
from rca.shop.world import PROMO_CODE, World

ITEM_WORDS = 4  # an item in an artifact is a product title, shortened to its first words


@dataclass(frozen=True)
class PlannedArtifact:
    ts: datetime
    kind: str
    source: str
    text: str
    group: str
    role: str
    cause: str | None


class _Fill(dict):
    """Placeholders not given stay as they are: a template with an unknown one is a bug the spec check would catch."""

    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def _context(world: World, fault: Fault | None, rng: np.random.Generator) -> _Fill:
    """The values for the placeholders ({category} {device} {pct} ...), from the fault's slice and knobs."""
    category = str(rng.choice(fault.slice.categories if fault and fault.slice.categories else CATEGORIES))
    device = str(rng.choice(fault.slice.devices if fault and fault.slice.devices else DEVICES))
    members = [i for i, c in enumerate(world.catalog.product_category) if c == category]
    title = world.catalog.product_title[int(rng.choice(members))]
    knobs = fault.knobs if fault else {}
    share = knobs.get("primary_failure_share") or knobs.get("unavailable_share") or knobs.get("promo_code_order_share")
    return _Fill(
        category=category,
        device=device,
        item=" ".join(title.split()[:ITEM_WORDS]),
        pct=f"{share * 100:.0f}" if share else str(int(rng.integers(15, 60))),
        minutes=str(int(rng.integers(5, 40))),
        version=(fault.deployment if fault and fault.deployment else world.service_version("search")),
        code=PROMO_CODE,
        amount=f"{knobs.get('delivery_fee', world.delivery_fee_amount):g}",
        n=str(int(rng.integers(40, 400))),
    )


def _relevant_groups(world: World, fault: Fault) -> list[str]:
    spec = world.spec.artifacts
    if fault.cause:
        return spec.cause_rules[fault.cause].relevant
    return [name for name, group in spec.group.items() if group.role == "outside" and group.fault == fault.outside]


def _wanted(world: World, incident: Incident, rng: np.random.Generator) -> list[tuple[str, int, Fault | None]]:
    """(group, how many, the fault it describes) for the whole incident."""
    rates, spec = world.spec.artifacts.rates, world.spec.artifacts
    if incident.text_trail == "none":
        return []
    if incident.text_trail == "explicit":
        return [(ref.group, ref.count, incident.faults[0] if incident.faults else None) for ref in incident.artifacts]
    wanted: list[tuple[str, int, Fault | None]] = []
    for fault in incident.faults:
        if rng.random() < rates.no_text_trail_share:
            continue  # this fault leaves no text behind at all, so the "evidence missing" paths stay honest
        groups = _relevant_groups(world, fault)
        count = int(rng.integers(rates.relevant_per_fault_min, rates.relevant_per_fault_max + 1))
        wanted += [(str(rng.choice(groups)), 1, fault) for _ in range(count)]
        misleading = spec.cause_rules[fault.cause].misleading if fault.cause else []
        if misleading and rng.random() < rates.misleading_share:
            wanted.append((str(rng.choice(misleading)), 1, fault))
        decoys = int(rng.integers(rates.decoys_per_fault_min, rates.decoys_per_fault_max + 1))
        wanted += [(str(rng.choice(spec.decoy_rules.groups)), 1, None) for _ in range(decoys)]
    return wanted


def plan_artifacts(world: World, incident: Incident, onset: datetime, rng: np.random.Generator) -> list[PlannedArtifact]:
    spec, planned, used = world.spec.artifacts, [], {}
    for group, count, fault in _wanted(world, incident, rng):
        templates: list[Template] = spec.templates_in(group)
        order = [templates[i] for i in rng.permutation(len(templates))]
        for _ in range(count):
            template = order[used.get(group, 0) % len(order)]
            used[group] = used.get(group, 0) + 1
            role = spec.group[group].role
            low, high = spec.timing["decoy" if role == "decoy" else template.kind]
            when = onset + timedelta(minutes=float(rng.uniform(low, high)))
            text = template.text.format_map(_context(world, fault, rng))
            planned.append(
                PlannedArtifact(when, template.kind, spec.sources[template.kind], text, group, role, spec.group[group].cause)
            )
    return sorted(planned, key=lambda a: a.ts)
