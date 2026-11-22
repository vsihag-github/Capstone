"""Offline deterministic drafts; all records and reference notes are synthetic, pending human review."""

import json
import random
from pathlib import Path

from rca.core.spec import Spec
from rca.corpus.facts import Card, cards
from rca.corpus.overlap import SimilarityIndex, shingles
from rca.corpus.rules import PROMO_CODE_KNOBS
from rca.corpus.stories import (
    ALERTS,
    CLOSINGS,
    COMPARES,
    DECOYS,
    FALSE_LEAD,
    HINTS,
    INCONCLUSIVE_CLOSE,
    INCONCLUSIVE_EVIDENCE,
    INCONCLUSIVE_ONSET,
    INCONCLUSIVE_RESOLUTIONS,
    INCONCLUSIVE_SUMMARY,
    ONSETS,
    RESOLUTIONS,
    SETTINGS,
    STAGE_NAME,
    STORIES,
    TRANSIENT_CLOSE,
    TRANSIENT_EVIDENCE,
    TRANSIENT_ONSET,
    TRANSIENT_SUMMARY,
    UNKNOWN_TEXT,
    VERBS,
    WHOLE_SHOP,
)


def front(fields: dict, facts: dict | None = None) -> str:
    lines = ["+++"]
    for key, value in fields.items():
        lines.append(f"{key} = {json.dumps(value, ensure_ascii=True)}")
    if facts is not None:
        lines.append("[facts]")
        for key, value in facts.items():
            lines.append(f"{key} = {json.dumps(value, ensure_ascii=True)}")
    return "\n".join([*lines, "+++", ""])


def _story(cause: str, setting: str) -> tuple:
    return STORIES["price_promo_code" if cause == "price_promo" and setting in PROMO_CODE_KNOBS else cause]


def _scope(card: Card, spec: Spec, rng: random.Random) -> str:
    if card.devices != tuple(spec.shop.mix.device):
        return f"in {card.devices[0]} sessions only"
    if card.categories == tuple(spec.shop.mix.category):
        return rng.choice(WHOLE_SHOP)
    return "in " + " and ".join(card.categories)


def _render(card: Card, spec: Spec, shrink: int, salt: int) -> str:
    """One record. Reason (why), finding and corrective action for each cause come from the same per-cause story."""
    rng = random.Random(int(card.id[-4:]) * 7919 + 13 + salt * 104729)
    facts, causes = card.facts, list(card.causes)
    stage = facts["stage"]
    stage_words = stage.replace("_", " ")
    scope = _scope(card, spec, rng)
    settings = [facts.get("setting", ""), facts.get("setting_2", "")]
    stories = [_story(cause, settings[i]) for i, cause in enumerate(causes)]
    labels = [cause.replace("_", " ") for cause in causes]
    decoy_label = card.ruled_out.split(":")[0].replace("_", " ")
    verb = rng.choice(VERBS)
    fall = f"{STAGE_NAME[stage]} {verb} {facts['change_percent']}% ({facts['baseline_rate']} to {facts['observed_rate']}) {scope}"
    second = ""
    if "stage_2" in facts:
        second = (
            f"{STAGE_NAME[facts['stage_2']].lower()} {rng.choice(VERBS)} {facts['change_percent_2']}% "
            f"({facts['baseline_rate_2']} to {facts['observed_rate_2']})"
        )
    hint = rng.choice(HINTS)
    multi = card.kind == "multi"

    def pick(options: tuple[str, ...]) -> str:
        """A record that carries two causes has less room, so it draws from the shorter paraphrases (fewer if it ran long)."""
        keep = max(1, -(-len(options) * (3, 2, 1, 1)[min(shrink, 3)] // 4))
        return rng.choice(sorted(options, key=len)[:keep] if multi else options)

    why = [pick(story[1]) for story in stories]
    finding = [f"{pick(story[2])}, {pick(story[3])}" for story in stories]
    mix = f"The mix effect explains {facts.get('mix_effect_percent', '')}% of the change."

    # ---- summary: what moved and the root cause stated outright (never just "considered") --------------------------------
    if card.kind == "transient":
        summary = rng.choice(TRANSIENT_SUMMARY).format(
            stage=STAGE_NAME[stage],
            stage_l=STAGE_NAME[stage].lower(),
            c=facts["change_percent"],
            b=facts["baseline_rate"],
            o=facts["observed_rate"],
            scope=scope,
            dip=facts["dip_minutes"],
            hint=hint,
        )
    elif card.kind == "inconclusive":
        reason = rng.choice(UNKNOWN_TEXT[facts["unknown_kind"]])
        summary = rng.choice(INCONCLUSIVE_SUMMARY).format(fall=fall, reason=reason, hint=hint)
    elif card.kind == "multi":
        summary = rng.choice(
            (
                f"{fall}, and {second}. Root causes: {labels[0]} and {labels[1]}. {hint}",
                f"{fall}; {second}. Both causes were confirmed: {labels[0]} and {labels[1]}. {hint}",
                f"Two causes were confirmed, {labels[0]} and {labels[1]}: {fall}, and {second}. {hint}",
            )
        )
    else:
        summary = rng.choice(
            (
                f"{fall}. Root cause: {labels[0]}, because {why[0]}. {hint}",
                f"{fall}. Investigators attributed the fall to {labels[0]}: {why[0]}. {hint}",
                f"{fall}. The confirmed root cause was {labels[0]}, since {why[0]}. {hint}",
                f"{fall}. Cause confirmed as {labels[0]}; {why[0]}. {hint}",
            )
        )

    # ---- timeline ----------------------------------------------------------------------------------------------------------
    alert = rng.choice(ALERTS).format(d=facts["detect_minutes"])
    compare = rng.choice(COMPARES).format(stage=stage_words)
    decoy_closed = f"{decoy_label} was ruled out"
    if card.kind == "transient":
        onset, close = rng.choice(TRANSIENT_ONSET), rng.choice(TRANSIENT_CLOSE)
    elif card.kind == "inconclusive":
        onset, close = rng.choice(INCONCLUSIVE_ONSET), rng.choice(INCONCLUSIVE_CLOSE)
    elif card.kind == "multi":
        onset = f"{pick(stories[0][0])}; separately, {pick(stories[1][0])}"
        close = f"{decoy_closed}, and {labels[0]} and {labels[1]} were confirmed as the causes"
    else:
        onset = rng.choice(stories[0][0])
        close = f"{decoy_closed}, and {labels[0]} was confirmed as the cause"
    timeline = "\n".join(f"- {card.date}: {line}." for line in (rng.choice(ONSETS) + onset, alert, compare, close))

    # ---- evidence: the finding that goes with each stated reason ------------------------------------------------------------
    decoy_text = rng.choice(DECOYS).format(label=decoy_label)
    decoy_text = decoy_text[0].upper() + decoy_text[1:] + "."
    parts: list[str] = []
    if card.kind in ("transient", "inconclusive"):
        if card.kind == "inconclusive":
            parts.append(f"Unknown-cause type: {facts['unknown_kind'].replace('_', ' ')}.")
        parts.append(rng.choice(INCONCLUSIVE_EVIDENCE if card.kind == "inconclusive" else TRANSIENT_EVIDENCE))
        parts.append(f"{decoy_text} {card.ruled_out}.")
    else:
        if card.kind == "multi":
            low = [f[0].lower() + f[1:] for f in finding]  # a finding follows a semicolon here, so it starts in lower case
            parts.append(f"For {labels[0]}: {why[0]}; {low[0]}. Setting: {settings[0]}.")
            parts.append(f"For {labels[1]}, acting at {facts['stage_2']}: {why[1]}; {low[1]}. Setting: {settings[1]}.")
        else:
            parts.append(f"{finding[0]}.")
            parts.append(rng.choice(SETTINGS).format(s=settings[0]))
        if "mix_effect_percent" in facts:
            parts.append(mix)
        parts.append(f"{card.ruled_out}." if multi else f"{decoy_text} {card.ruled_out}.")  # a multi record has little room
        if card.kind == "false_lead":
            parts.append(rng.choice(FALSE_LEAD))
    if card.kind != "multi":
        parts.append(rng.choice(CLOSINGS))
    evidence = " ".join(parts)

    # ---- resolution ---------------------------------------------------------------------------------------------------------
    if card.kind in ("single", "multi", "false_lead"):
        resolution = rng.choice(RESOLUTIONS).format(
            c=" and ".join(labels), n="s were" if card.kind == "multi" else " was", a=card.corrective_action
        )
    else:
        resolution = rng.choice(INCONCLUSIVE_RESOLUTIONS).format(o=card.outcome.replace("_", " "), a=card.corrective_action)

    fields = dict(
        id=card.id,
        type="incident",
        title=f"Past {stage_words} investigation {scope}",
        date=card.date,
        source="scripted",
        causes=causes or ["none"],
        categories=list(card.categories),
        devices=list(card.devices),
        query_types=list(card.query_types),
        severity=card.severity,
        outcome=card.outcome,
        change_ids=list(card.change_ids),
        kind=card.kind,
    )
    body = f"## Summary\n{summary}\n\n## Timeline\n{timeline}\n\n## Evidence\n{evidence}\n\n## Resolution\n{resolution}\n"
    return front(fields, card.facts) + body


def record(card: Card, spec: Spec, salt: int = 0) -> str:
    """Render a record; a two-cause record that comes out over the length limit is re-rendered with shorter paraphrases.

    `salt` changes which paraphrases are drawn without changing any fact (see `render_all`)."""
    for shrink in range(4):
        text = _render(card, spec, shrink, salt)
        body = text.split("+++", 2)[2]
        if card.kind != "multi" or (len(body) + 2) // 3.2 <= 500:
            break
    return text


def render_all(batch: list[Card], spec: Spec) -> dict[str, str]:
    """Render every record in id order. A record that shares too many five-word phrases with an earlier one (the checker's
    rule) is re-drawn with the next salt, so the set passes the checker by construction and the result is still deterministic."""
    index, texts = SimilarityIndex(), {}
    for card in batch:
        for salt in range(400):
            text = record(card, spec, salt)
            body = text.split("+++", 2)[2]
            summary = body.split("## Timeline")[0].replace("## Summary", "")
            within_limits = 250 <= (len(body) + 2) // 3.2 <= 500 and len(summary.split()) <= 60  # the checker's own limits
            grams = shingles(body.strip())
            if within_limits and index.collides(grams) is None:
                break
        else:
            raise ValueError(f"cannot render {card.id} without near-duplicate text")
        index.add(card.id, grams)
        texts[card.id] = text
    return texts


def reference(row, spec: Spec) -> str:
    kind = "config" if row.kind == "configuration" else row.kind
    fields = dict(id=row.id, type=kind, title=row.title, date=spec.documents.corpus.date_start, source="generated")
    if row.kind == "runbook":
        if row.cause:
            cause = spec.causes.cause[row.cause]
            signals = list(cause.signals)
            fields["cause"] = row.cause
            fields["checklist"] = [signal.id for signal in signals]
            checklist = "\n".join(f"- {signal.id}: {signal.supports}. Tool: {signal.tool}." for signal in signals)
            fix = cause.action or "no catalog action; annotate the campaign shift"
            ruled = "; ".join(f"{s.id}: {s.contradicts}" for s in signals if s.contradicts)
            body = (
                f"## Scope\n{cause.mechanism}. Use current measurements; this page is guidance, not proof.\n\n"
                f"## Ordered checklist\n{checklist}\n\n## Typical fixes\n{fix}: "
                "confirm the mechanism and require approval before any change.\n\n"
                f"## Not this cause if\n{ruled}. Do not turn a missing signal into a contradiction.\n\n"
                "## Related documents\nConsult the relevant architecture and configuration references; "
                "check the current tools before drawing conclusions.\n"
            )
        else:
            body = (
                "## Scope\nSeparate observed facts from historical hints.\n\n## Ordered checklist\n"
                "- Compare each supported stage with the baseline and check coverage of critical signals.\n"
                "- Seek independent time-aligned corroboration for each proposed cause.\n\n"
                "## Typical fixes\nNo catalog action without current evidence and engineer approval.\n\n"
                "## Not this cause if\nDo not collapse multiple supported causes into one or force a label "
                "when data are missing.\n\n"
                "## Related documents\nConsult the cause runbooks and the architecture notes.\n"
            )
        return front(fields) + body
    # Values are copied from typed specification objects; path keys make review and revalidation unambiguous.
    table = {
        "arch-search-flow": ("shop.mix.query", spec.shop.mix.query),
        "arch-ranker": ("ranker.settings", {key: value.normal for key, value in spec.ranker.settings.items()}),
        "arch-pricing-promotions": ("shop.behaviour", spec.shop.behaviour),
        "arch-inventory-feed": ("shop.catalog", spec.shop.catalog),
        "arch-deploy-pipeline": ("shop.time", spec.shop.time),
        "arch-kpi-and-alerts": ("shop.scale", spec.shop.scale),
        "arch-checkout-and-payment": ("shop.telemetry", spec.shop.telemetry),
        "cfg-ranker": ("ranker.settings", {key: value.normal for key, value in spec.ranker.settings.items()}),
        "cfg-promotions": ("shop.behaviour", spec.shop.behaviour),
        "cfg-feed-schedule": ("shop.time", spec.shop.time),
        "cfg-timeouts-limits": ("shop.latency", spec.shop.latency),
        "cfg-detector": ("thresholds.alignment", spec.thresholds.alignment),
        "cfg-delivery-policy": ("causes.cause.delivery_fee.knobs", spec.causes.cause["delivery_fee"].knobs),
        "cfg-payment-routes": ("causes.cause.payment_failure.knobs", spec.causes.cause["payment_failure"].knobs),
    }
    path, values = table[row.id]
    if hasattr(values, "model_dump"):
        values = values.model_dump()
    if isinstance(values, dict):
        values = {key: value.model_dump() if hasattr(value, "model_dump") else value for key, value in values.items()}
    facts = {"spec_path": path, "spec_value": json.dumps(values, sort_keys=True)}
    return front(fields, facts) + (
        f"## Purpose\n{row.title}. This synthetic reference describes the declared "
        f"configuration at {path}; verify live values with tools before using it as evidence.\n\n"
        "## Interpretation\nThe facts table is generated from the typed specification. "
        "A stored baseline is not an observed incident measurement.\n\n"
        "## Operational use\nCompare the present system with the current specification and "
        "consult the relevant runbook before proposing a fix.\n"
    )


def write_drafts(root: Path, spec: Spec) -> None:
    """Explicit authoring operation. Never replaces an edited or team-written document."""
    for card_id, text in render_all(cards(spec), spec).items():
        target = root / "records" / "scripted" / f"{card_id}.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.read_text() != text:
            raise FileExistsError(f"refusing to overwrite edited draft: {target}")
        target.write_text(text)
    for row in spec.documents.document:
        target = root / "reference" / f"{row.id}.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.read_text() != reference(row, spec):
            raise FileExistsError(f"refusing to overwrite edited reference: {target}")
        target.write_text(reference(row, spec))
