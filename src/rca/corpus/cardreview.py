"""Readable review sheet for LLM fact cards: what a human needs to sign off a card, without reading JSON."""

import json
from pathlib import Path

from pydantic import ValidationError

from rca.core.spec import Spec
from rca.corpus import cardcheck
from rca.corpus.cardschema import LlmFacts
from rca.corpus.facts import Card, cards

CHECKLIST = (
    "Evidence points at the named cause(s) and not at something else",
    "Numbers are believable for this kind of incident and not copy-pasted from other cards",
    "The ruled-out cause is excluded for a sensible reason",
    "Decoy (false leads only) is a harmless, neutral log entry that fits the ruled-out cause",
)


def _meaning(spec: Spec) -> dict[str, dict[str, str]]:
    return {
        signal.id: {"supports": signal.supports or "", "contradicts": signal.contradicts or ""}
        for body in spec.causes.cause.values()
        for signal in body.signals
    }


def _measures(measures: dict) -> str:
    return ", ".join(f"{name} = {value}" for name, value in measures.items()) or "no numbers"


def _reading_line(reading: dict, meaning: dict) -> str:
    status = reading["status"]
    detail = reading.get("logged_change") and f"; logged change: {reading['logged_change']}" or ""
    why = meaning.get(reading["id"], {}).get("supports" if status == "supports" else "contradicts", "")
    return f"- `{reading['id']}` **{status}** ({_measures(reading.get('measures', {}))}{detail})" + (f"  \n  _spec meaning: {why}_" if why else "")


def _verdict(card: Card, facts: dict, spec: Spec) -> list[str]:
    try:
        return cardcheck.validate(card, LlmFacts.model_validate(facts), spec)
    except ValidationError as error:
        return [f"card JSON does not match the current schema ({error.error_count()} problem(s)); regenerate it"]


def _section(card: Card, record: dict, spec: Spec, meaning: dict) -> str:
    facts, target = record["facts"], card.facts
    headline = f"{target['stage']} down {target['change_percent']}% ({target['setting']})"
    if "second_stage" in target:
        headline += f"; {target['second_stage']} down {target['second_change_percent']}% ({target['second_setting']})"
    lines = [
        f"## {card.id}: {card.kind}, cause(s): {', '.join(card.causes) or 'none confirmed'}",
        f"Slice: {card.categories[0]} / {card.devices[0]} / {card.query_types[0]} | Headline (code-owned): {headline} | Ruled out: {card.other or 'n/a'}",
        f"Model: {record['provenance']['model']}, {record['provenance']['attempts']} attempt(s)",
        "",
        "**Readings**",
        *([_reading_line(r, meaning) for r in facts["signals"]] or ["- none"]),
        "",
        "**Ruled out**",
        *[f"- {r['cause']} via `{r['signal_id']}` ({_measures(r.get('measures', {}))}" + (f"; logged change: {r['logged_change']}" if r.get("logged_change") else "") + ")" for r in facts["ruled_out"]],
    ]
    if facts.get("decoy"):
        decoy = facts["decoy"]
        lines += ["", f"**Decoy**: {decoy['change_type']}: \"{decoy['text']}\"" + (f" ({decoy['minutes_before_onset']} min before onset)" if "minutes_before_onset" in decoy else "")]
    problems = _verdict(card, facts, spec)
    lines += ["", "**Current validator**: " + ("passes" if not problems else "FAILS: " + "; ".join(problems[:4])), "", *[f"- [ ] {item}" for item in CHECKLIST], "- Verdict: OK / FIX / REJECT   Notes: ", "", "---", ""]
    return "\n".join(lines)


def write_sheet(spec: Spec, cards_dir: Path, output: Path) -> int:
    by_id = {card.id: card for card in cards(spec)}
    meaning = _meaning(spec)
    files = sorted(cards_dir.glob("inc-*.json"))
    sections = [_section(by_id[(record := json.loads(f.read_text()))["target"]["id"]], record, spec, meaning) for f in files]
    header = (
        f"# LLM fact-card review sheet ({len(files)} cards, all drafts)\n\n"
        "Headline figures, causes, slice and ids are written by code. Judge only what the model wrote: readings, ruled-out cause, decoy.\n"
        "Mark each card OK, FIX or REJECT. Nothing here is approved until you say so.\n\n---\n\n"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(header + "\n".join(sections), encoding="utf-8")
    return len(files)
