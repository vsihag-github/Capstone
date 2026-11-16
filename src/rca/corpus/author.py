"""Offline deterministic drafts; all records and reference notes are synthetic, pending human review."""

import json
import random
from pathlib import Path

from rca.core.spec import Spec
from rca.corpus.facts import Card, cards


def front(fields: dict, facts: dict | None = None) -> str:
    lines = ["+++"]
    for key, value in fields.items():
        lines.append(f"{key} = {json.dumps(value, ensure_ascii=True)}")
    if facts is not None:
        lines.append("[facts]")
        for key, value in facts.items():
            lines.append(f"{key} = {json.dumps(value, ensure_ascii=True)}")
    return "\n".join([*lines, "+++", ""])


def record(card: Card, spec: Spec) -> str:
    rng = random.Random(int(card.id[-4:]))
    lead = card.causes[0] if card.causes else "unknown"
    stage = card.facts["stage"].replace("_", " ")
    summary = (
        f"An earlier {card.kind.replace('_', ' ')} shop episode affected {card.categories[0]} on {card.devices[0]} "
        f"for {card.query_types[0]} searches. {stage.capitalize()} moved after a local change; "
        f"{lead.replace('_', ' ')} was {'not established' if not card.causes else 'considered'}. "
        "This prior incident is a similarity hint, not evidence about a current alert."
    )
    fields = dict(
        id=card.id,
        type="incident",
        title=f"Past {stage} investigation in {card.categories[0]}",
        date=card.date,
        source="scripted",
        causes=list(card.causes) or ["none"],
        categories=list(card.categories),
        devices=list(card.devices),
        query_types=list(card.query_types),
        severity=card.severity,
        outcome=card.outcome,
        change_ids=list(card.change_ids),
        kind=card.kind,
    )
    evidence = (
        f"The synthetic comparison gives a baseline rate of {card.facts['baseline_rate']} and a later "
        f"rate of {card.facts['observed_rate']}; the relative change is {card.facts['change_percent']}%. "
        f"The first detection took {card.facts['detect_minutes']} minutes. The affected stage is "
        f"{card.facts['stage']} and the setting under inspection is {card.facts['setting']}. "
        f"We checked a competing explanation: {card.ruled_out}. {card.decoy}."
    )
    options = [
        "The figures describe this synthetic past case only; they must not be carried over to a new alert.",
        "A coincident change alone was not sufficient: timing and stage-specific comparisons were needed.",
        "Investigators compared the slice with the unaffected population before assigning a cause.",
        "The historical label is not a substitute for checking current telemetry and the change log.",
    ]
    rng.shuffle(options)
    timeline = (
        f"- {card.date}: the scenario started when {card.why}.\n"
        f"- {card.date}: investigators compared the affected slice with the earlier baseline.\n"
        f"- {card.date}: the signal at {stage} was reviewed against a competing hypothesis.\n"
        f"- {card.date}: the team recorded the result and follow-up without treating the change alone as proof."
    )
    resolution = (
        f"The recorded outcome was {card.outcome.replace('_', ' ')}. The corrective action was "
        f"{card.corrective_action}. Confirm recovery against the same slice and the same stage; "
        "if confirming telemetry is absent, retain an inconclusive label rather than invent a diagnosis."
    )
    padding = rng.choice(options) + " " + rng.choice(options)
    if len(card.causes) > 1:
        padding += (
            f" Another aligned mechanism involved {card.causes[1].replace('_', ' ')}; "
            "each stage needs separate corroboration before treating the combination as resolved."
        )
    if card.kind == "inconclusive":
        padding += " An unclassified failure or missing telemetry cannot establish one of the catalog causes."
    elif card.kind == "transient":
        padding += " The retest recovered, so no durable decline was confirmed."
    elif card.kind == "false_lead":
        padding += " The suspected change was a false lead; the stage signature pointed elsewhere."
    body = (
        f"## Summary\n{summary}\n\n## Timeline\n{timeline}\n\n## Evidence\n{evidence} {padding}\n\n## Resolution\n{resolution}\n"
    )
    # Seeded register changes across the entire body, not just a token swap in the title.
    alternatives = {
        "the scenario started when": ("onset followed:", "initial observation:", "the trigger was:", "onset reflected:"),
        "investigators compared the affected slice with the earlier baseline": (
            "the team checked the selected cohort against baseline",
            "analysts inspected historical cohort rates",
            "an earlier comparison was made for the affected slice",
            "the cohort baseline was inspected",
        ),
        "the signal at": ("the footprint at", "the measurement at", "the stage comparison at", "the trajectory at"),
        "was reviewed against a competing hypothesis": (
            "was checked against a competing explanation",
            "was contrasted with an alternate cause",
            "was audited alongside a second theory",
            "was weighed against an unrelated change",
        ),
        "the team recorded the result and follow-up without treating the change alone as proof": (
            "the finding was documented after checks rather than inferred from timing",
            "analysts recorded the outcome after comparing the independent signals",
            "the final note distinguished correlation from a supported mechanism",
            "the historical investigation closed with explicit evidence gaps",
        ),
        "The synthetic comparison gives a baseline rate of": (
            "The prior case measured baseline rate",
            "In the synthetic history, baseline rate was",
            "The reference cohort's baseline rate was",
            "Historical baseline rate measured",
        ),
        "and a later rate of": ("and subsequent rate", "followed by rate", "versus later rate", "against observed rate"),
        "We checked a competing explanation:": (
            "An alternative hypothesis was examined:",
            "Investigators ruled out this lead:",
            "A rival explanation failed checks:",
            "Another theory was tested:",
        ),
        "The recorded outcome was": (
            "Final disposition:",
            "This case ended as",
            "The historical label was",
            "The decision remained",
        ),
    }
    for original, choices in alternatives.items():
        body = body.replace(original, rng.choice(choices))
    variants = {
        "An earlier": ("A prior", "One archived", "A historical", "The earlier", "An older", "An archived"),
        "shop episode affected": (
            "store investigation involved",
            "retail case covered",
            "shop decline concerned",
            "cohort incident involved",
            "past episode touched",
            "retail issue affected",
        ),
        "moved after a local change": (
            "shifted around an update",
            "dropped after a rollout",
            "deviated after a change",
            "moved with the new setting",
            "changed near onset",
            "shifted when settings changed",
        ),
        "This prior incident is a similarity hint, not evidence about a current alert": (
            "A past example cannot establish today's cause",
            "Similarity does not establish today's cause",
            "Current telemetry must support any new diagnosis",
            "Old cases are context rather than current evidence",
            "Use the earlier event as a hint, never as proof",
            "Today's alert needs independently measured evidence",
        ),
        "The first detection took": (
            "Detection lag was",
            "The alert came after",
            "It took",
            "Time until detection was",
            "Monitoring flagged it after",
            "The detector saw it after",
        ),
        "The affected stage is": (
            "The focal stage was",
            "The funnel stage was",
            "Inspect the stage called",
            "The footprint concerns",
            "The stage being checked is",
            "The observed stage was",
        ),
        "and the setting under inspection is": (
            "with configuration field",
            "alongside the setting",
            "and relevant setting",
            "next to the knob",
            "with setting",
            "paired with field",
        ),
        "Confirm recovery against the same slice and the same stage": (
            "Verify restoration within this cohort",
            "Check the original stage for recovery",
            "Measure the cohort again after intervention",
            "Use the original funnel stage to verify improvement",
            "Revisit baseline behavior in the affected population",
            "Compare the recovery window with the original slice",
        ),
        "if confirming telemetry is absent, retain an inconclusive label rather than invent a diagnosis": (
            "missing measurements mean the answer remains uncertain",
            "without confirming data the case remains unresolved",
            "do not infer a result from a missing observation",
            "uncertain evidence calls for an inconclusive outcome",
            "absent telemetry does not justify confidence",
            "request missing signals before closing the case",
        ),
    }
    for original, choices in variants.items():
        body = body.replace(original, rng.choice(choices))
    if len(body) / 3.2 > 500:
        body = body.replace(
            "The figures describe this synthetic past case only; they must not be carried over to a new alert.", ""
        )
        body = body.replace("The historical label is not a substitute for checking current telemetry and the change log.", "")
    if card.id in {"inc-0370", "inc-0390"}:
        body = body.replace("A suspected", "An unrelated")
        body = body.replace("the relative change is", "the proportional difference is")
        body = body.replace("the recorded result", "the documented outcome")
    return front(fields, card.facts) + body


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
    for card in cards(spec):
        target = root / "records" / "scripted" / f"{card.id}.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.read_text() != record(card, spec):
            raise FileExistsError(f"refusing to overwrite edited draft: {target}")
        target.write_text(record(card, spec))
    for row in spec.documents.document:
        target = root / "reference" / f"{row.id}.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.read_text() != reference(row, spec):
            raise FileExistsError(f"refusing to overwrite edited reference: {target}")
        target.write_text(reference(row, spec))
