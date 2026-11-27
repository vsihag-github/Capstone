"""Offline deterministic drafts; all records and reference notes are synthetic, pending human review."""

import json
from pathlib import Path

from rca.core.spec import Spec
from rca.corpus.facts import Card, cards
from rca.corpus.narrative import body, stage_text


def front(fields: dict, facts: dict | None = None) -> str:
    lines = ["+++"]
    for key, value in fields.items():
        lines.append(f"{key} = {json.dumps(value, ensure_ascii=True)}")
    if facts is not None:
        lines.append("[facts]")
        for key, value in facts.items():
            lines.append(f"{key} = {json.dumps(value, ensure_ascii=True)}")
    return "\n".join([*lines, "+++", ""])


def record_fields(card: Card) -> dict:
    """Front matter every scripted record carries; all of it is code-owned (check.py compares it with the seeded card)."""
    return dict(
        id=card.id,
        type="incident",
        title=f"Past {stage_text(card.facts['stage'])} investigation in {card.categories[0]}",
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


def record(card: Card, spec: Spec) -> str:
    return front(record_fields(card), card.facts) + body(card, spec)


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


def write_drafts(root: Path, spec: Spec, *, replace_scripted: bool = False) -> None:
    """Explicit authoring operation. Never replaces an edited or team-written document.

    ``replace_scripted`` re-renders the scripted incident records only (they are fully generated from the cards);
    reference documents are still protected.
    """
    for card in cards(spec):
        target = root / "records" / "scripted" / f"{card.id}.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and not replace_scripted and target.read_text() != record(card, spec):
            raise FileExistsError(f"refusing to overwrite edited draft: {target}")
        target.write_text(record(card, spec))
    for row in spec.documents.document:
        target = root / "reference" / f"{row.id}.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.read_text() != reference(row, spec):
            raise FileExistsError(f"refusing to overwrite edited reference: {target}")
        target.write_text(reference(row, spec))
