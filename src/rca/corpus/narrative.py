"""Render the body of a scripted incident record from its card (corpus/AUDIT_GUIDELINES.md, rules G7-G16).

Nothing is invented: causes, stages, settings, actions and signals come from the card and the spec; every figure is in
the facts table. Optional sentences are dropped, never the required ones, when the body would exceed check.py's budget.
Wording lives in ``phrasebook``; this module only decides which pieces a record needs.
"""

import random

from rca.core.spec import Spec
from rca.corpus import phrasebook as pb
from rca.corpus import remediation, rules
from rca.corpus.facts import Card

RENDER_SEED = 32  # picked so no two records share too many five-word sequences (check.py); change only with a re-check
MAX_BODY_CHARS = 1600  # check.py: (len + 2) // 3.2 must stay within 500 estimated tokens
STAGE_TEXT = {rules.NO_STAGE: "overall KPI"}
KIND_PHRASE = {
    "single": "single-cause",
    "multi": "two-cause",
    "false_lead": "false-lead",
    "transient": "transient",
    "inconclusive": "inconclusive",
}


def stage_text(stage: str) -> str:
    return STAGE_TEXT.get(stage, stage.replace("_", " "))


def _upper(text: str) -> str:
    return text[:1].upper() + text[1:]


def _lower(text: str) -> str:
    return text[:1].lower() + text[1:]


def _setting(spec: Spec, cause: str, recorded: str) -> str:
    """The knob a leg used; a pair's shared-stage second cause has no recorded knob, so any of its knobs reads the same."""
    return recorded or next(iter(spec.causes.cause[cause].knobs))


def _legs(card: Card, spec: Spec) -> list[tuple[str, str]]:
    recorded = [card.facts["setting"], card.facts.get("second_setting", "")]
    return [(cause, _setting(spec, cause, knob)) for cause, knob in zip(card.causes, recorded, strict=False)]


def _trigger(rng: random.Random, cause: str, setting: str) -> str:
    return rng.choice(pb.TRIGGERS.get((cause, setting)) or pb.TRIGGERS[(cause, None)])


def _signals(rng: random.Random, spec: Spec, cause: str, setting: str, count: int) -> str:
    """Pick checklist signals that fit this incident's knob and cite them by id and tool so they can be audited."""
    skip = pb.NOT_PROMO if setting.startswith(rules.PROMO_CODE_PREFIX) else pb.PROMO_ONLY if cause == "price_promo" else set()
    eligible = [s for s in spec.causes.cause[cause].signals if not s.id.startswith("text.") and s.id not in skip]
    chosen = sorted(rng.sample(eligible, min(count, len(eligible))), key=eligible.index)
    cited = "; ".join(f"{rng.choice(pb.SIGNALS[s.id])} ({s.id}, via {s.tool})" for s in chosen)
    if count == 2 and rng.random() < 0.5:  # a single-cause record: the summary already named the cause
        return rng.choice(pb.SOLO_SIGNAL_OPENERS) + cited + "."
    return rng.choice(pb.SIGNAL_OPENERS).format(rules.cause_label(spec, cause)) + cited + "."


def _figures(rng: random.Random, facts: dict) -> str:
    name = stage_text(facts["stage"])
    return rng.choice(pb.FIGURES).format(
        Name=_upper(name), name=name, b=facts["baseline_rate"], o=facts["observed_rate"], c=facts["change_percent"]
    )


def _stage_line(rng: random.Random, facts: dict) -> str:
    if facts["setting"] == "none":
        return rng.choice(pb.NO_SETTING_LINES).format(stage=facts["stage"])
    return rng.choice(pb.STAGE_LINES).format(stage=facts["stage"], setting=facts["setting"])


def _second_leg(rng: random.Random, facts: dict) -> str:
    """Compact figures for the second stage of a pair (the first stage gets the full sentences)."""
    return rng.choice(pb.SECOND_LEG).format(
        stage=facts["second_stage"], setting=facts["second_setting"], b=facts["second_baseline_rate"],
        o=facts["second_observed_rate"], c=facts["second_change_percent"],
    )


def _summary(card: Card, spec: Spec, rng: random.Random) -> str:
    labels = [rules.cause_label(spec, cause) for cause in card.causes]
    decoy = pb.DECOY_CHANGE.get(card.other, "")
    clause = rng.choice(pb.SUMMARY_CLAUSES[card.kind]).format(
        a=labels[0] if labels else "", b=labels[1] if len(labels) > 1 else "", decoy=decoy
    )
    verb = "dipped briefly" if card.kind == "transient" else "fell"
    return (
        f"{rng.choice(pb.OPENERS)} {KIND_PHRASE[card.kind]} {rng.choice(pb.EPISODE_VERBS)} {card.categories[0]} on "
        f"{card.devices[0]} for {card.query_types[0]} searches. {_upper(stage_text(card.facts['stage']))} {verb}; "
        f"{clause}. {rng.choice(pb.HINTS)}"
    )


def _timeline(card: Card, spec: Spec, rng: random.Random) -> str:
    stage = stage_text(card.facts["stage"])
    prefix = rng.choice(pb.TRIGGER_PREFIXES)
    if card.kind in pb.ONSET_LINES:
        lines = [f"{prefix} {rng.choice(pb.ONSET_LINES[card.kind]).format(stage=stage)}"]
    else:
        legs = _legs(card, spec)
        lines = [f"{prefix} {_trigger(rng, *legs[0])}."]
        if len(legs) == 2:
            lines.append(f"{rng.choice(pb.SECOND_TRIGGER_PREFIXES)} {_trigger(rng, *legs[1])}.")
    lines.append(rng.choice(pb.DETECT_LINES).format(stage=stage, minutes=card.facts["detect_minutes"]))
    if len(card.causes) < 2:  # a pair's timeline already carries two triggers; the budget has no room for generic filler
        lines.append(rng.choice(pb.COMPARE_LINES))
    decoy = pb.DECOY_CHANGE.get(card.other, "change")
    lines.append(rng.choice(pb.OUTCOME_LINES[card.kind]).format(decoy=decoy))
    return "\n".join(f"- {card.date}: {line}" for line in lines)


def _evidence_core(card: Card, spec: Spec, rng: random.Random) -> list[str]:
    facts = card.facts
    parts = [_figures(rng, facts), _stage_line(rng, facts)]
    if "second_stage" in facts:
        parts.append(_second_leg(rng, facts))
    elif len(card.causes) == 2:
        parts.append(f"Both causes act on {facts['stage']}, so the split of the drop between them is not determined.")
    if card.kind == "transient":
        parts.append(rng.choice(pb.TRANSIENT_EVIDENCE))
    elif card.kind == "inconclusive":
        parts.append(_upper(rng.choice(pb.FLAVOR_TEXT[card.flavor])) + ".")
    else:
        per_cause = 2 if len(card.causes) == 1 else 1
        parts += [_signals(rng, spec, cause, setting, per_cause) for cause, setting in _legs(card, spec)]
        if all(rules.kpi_stays_flat(spec, cause) for cause in card.causes):
            parts.append(rng.choice(pb.FLAT_KPI))
    return parts


def _ruled_out(card: Card, spec: Spec, rng: random.Random) -> str:
    """One alternative catalog cause and the contradiction that excluded it (never 'its stage was absent')."""
    if not card.other:
        return ""
    quiet, decoy = pb.RULED_OUT[card.other]
    name = rules.cause_label(spec, card.other)
    if card.kind == "false_lead":
        return (
            f"A {pb.DECOY_CHANGE[card.other]} was logged near onset and suspected first, but {decoy}; "
            f"it was a false lead and {rules.cause_label(spec, card.causes[0])} was the confirmed cause."
        )
    reason = decoy if card.kind == "inconclusive" else quiet  # inconclusive: the change log itself may be what is missing
    return rng.choice((f"{_upper(name)} was ruled out because ", f"The {name} lead failed: ")) + reason + "."


def _resolution(card: Card, spec: Spec, rng: random.Random) -> str:
    if card.kind in pb.CLOSINGS:
        return f"{rng.choice(pb.CLOSINGS[card.kind])} {remediation.closing_note(rng, card.kind)}"
    steps = []
    for cause in card.causes:
        action = spec.causes.cause[cause].action
        what = spec.actions.action[action].what if action and len(card.causes) == 1 and rng.random() < 0.5 else ""
        steps.append(f"{action} ({_lower(what)})" if what else action or rules.TRAFFIC_MIX_NOTE)
    legs = [(cause, stage_text(rules.cause_stage(spec, cause, setting))) for cause, setting in _legs(card, spec)]
    return f"{rng.choice(pb.RESOLVED_HEADS)} Corrective action: {' then '.join(steps)}. {remediation.resolved_note(rng, spec, legs)}"


def resolution_text(card: Card, spec: Spec) -> str:
    """The Resolution section on its own: spec-bound remediation (G11, G17) that a model-written record reuses unchanged."""
    return _resolution(card, spec, random.Random(f"{RENDER_SEED}:{card.id}:resolution"))


def body(card: Card, spec: Spec) -> str:
    """Compose the four sections; add optional cautions only while the whole body still fits the length budget."""
    rng = random.Random(f"{RENDER_SEED}:{card.id}")
    summary, timeline = _summary(card, spec, rng), _timeline(card, spec, rng)
    evidence = _evidence_core(card, spec, rng)
    ruled_out = _ruled_out(card, spec, rng)
    resolution = _resolution(card, spec, rng)
    cautions = rng.sample(pb.CAUTIONS, 3)

    def render(extra: list[str], with_ruled_out: bool) -> str:
        parts = evidence + ([ruled_out] if with_ruled_out and ruled_out else []) + extra
        return f"## Summary\n{summary}\n\n## Timeline\n{timeline}\n\n## Evidence\n{' '.join(parts)}\n\n## Resolution\n{resolution}\n"

    for with_ruled_out in (True, False):
        for extra in (cautions, cautions[:2], cautions[:1], []):
            text = render(extra, with_ruled_out)
            if len(text) <= MAX_BODY_CHARS:
                return text
    raise ValueError(f"{card.id}: required content exceeds the {MAX_BODY_CHARS}-character budget")
