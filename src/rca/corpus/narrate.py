"""LLM-written incident records from the fact cards.

Code owns the front matter, the title, every headline figure and the Resolution (spec-bound remediation, rules G11 and
G17). The model writes only the Summary, the Timeline and the Evidence prose. The finished record is judged by the same
structural check and semantic audit as every scripted record; a failing one is sent back with the exact errors and, after
the retries, is left out (the deterministic record for that id stays). Nothing here marks a record as reviewed.
"""

import hashlib
import json
import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from rca.core.spec import Spec
from rca.corpus import audit, rules
from rca.corpus.author import front, record_fields
from rca.corpus.cardschema import LlmFacts
from rca.corpus.check import NUMBER, body_numbers, check_record, parse_text
from rca.corpus.facts import Card, cards
from rca.corpus.generate import Outcome, run_batch, select
from rca.corpus.llm import Chat, parse_json
from rca.corpus.narrative import MAX_BODY_CHARS, resolution_text, stage_text

MIN_BODY_CHARS = 800  # check.py: (len + 2) // 3.2 must reach 250 estimated tokens
TIMELINE_LINES = 4  # what the prompt's length budget assumes; check.py allows 3..6
TYPOGRAPHY = str.maketrans(
    {"\u2014": "-", "\u2013": "-", "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u00a0": " "}
)
FIGURE_MEANING = {
    "baseline_rate": "the stage's normal rate, in percent",
    "observed_rate": "the stage's rate during the incident, in percent",
    "change_percent": "the relative drop, in percent",
    "detect_minutes": "minutes from onset until the alert fired",
    "second_baseline_rate": "the second stage's normal rate, in percent",
    "second_observed_rate": "the second stage's rate during the incident, in percent",
    "second_change_percent": "the second stage's relative drop, in percent",
}
SYSTEM = (
    "You write three parts of one synthetic past incident record for an online shop's search funnel: a summary, a timeline "
    "and an "
    "evidence paragraph, as one JSON object. Everything you may state is in the task; invent no cause, signal, figure, action or "
    "change. Write like a short engineering post-mortem: past tense, specific, plain. Reply with the JSON object only."
)


class Sections(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str = Field(min_length=40)
    timeline: list[str] = Field(min_length=3, max_length=6)
    evidence: str = Field(min_length=80)


def _clean(text: str) -> str:
    return " ".join(text.translate(TYPOGRAPHY).split())


def _timeline_line(text: str) -> str:
    """The model writes sentences; code owns the '- date:' prefix check.py requires."""
    return _clean(re.sub(r"^\s*(?:-\s*)?(?:\d{4}-\d{2}-\d{2}\s*:?\s*)?", "", text))


def required_numbers(card: Card) -> list[str]:
    return sorted({token for value in card.facts.values() for token in NUMBER.findall(str(value))}, key=float)


def required_words(card: Card) -> list[str]:
    return [str(value) for value in card.facts.values() if not NUMBER.search(str(value))]


def _legs(card: Card) -> list[tuple[str, str]]:
    return list(zip(card.causes, [card.facts["setting"], card.facts.get("second_setting", "")], strict=False))


def _setting_meaning(spec: Spec, cause: str, setting: str) -> str:
    """The first clause of a knob's note, when it has no figures to copy from (the note's own numbers are not this incident's)."""
    knob = spec.causes.cause[cause].knobs.get(setting)
    clause = knob.note.split(";")[0] if knob else ""
    return "" if re.search(r"\d", clause) else clause


def _cause_notes(card: Card, spec: Spec) -> list[dict]:
    return [
        {
            "cause": rules.cause_label(spec, cause),
            "mechanism": spec.causes.cause[cause].mechanism,
            "knob": setting or None,
            "knob_means": _setting_meaning(spec, cause, setting) or None,
        }
        for cause, setting in _legs(card)
    ]


def _readings(card: Card, facts: LlmFacts, spec: Spec) -> dict[str, list[dict]]:
    """Per confirmed cause, the supporting readings the Evidence may cite by id (G8)."""
    out = {}
    for cause in card.causes:
        signals = {signal.id: signal for signal in spec.causes.cause[cause].signals}
        out[rules.cause_label(spec, cause)] = [
            {
                "signal_id": reading.id,
                "tool": signals[reading.id].tool,
                "means_when_supporting": signals[reading.id].supports,
                "measures": reading.measures,
                "logged_change": reading.logged_change,
            }
            for reading in facts.signals
            if reading.status == "supports" and reading.id in signals
        ]
    return out


def _ruled_out(facts: LlmFacts, spec: Spec) -> list[dict]:
    out = []
    for item in facts.ruled_out:
        signal = next(s for s in spec.causes.cause[item.cause].signals if s.id == item.signal_id)
        out.append(
            {
                "cause": rules.cause_label(spec, item.cause),
                "what_contradicted_it": signal.contradicts,
                "measures": item.measures,
                "logged_change": item.logged_change,
            }
        )
    return out


def _kind_words(card: Card) -> tuple[list[str], list[str]]:
    """(phrases the text must contain, phrases it must not) from the audit's kind checks (G9, G12, G13)."""
    say, avoid = [], list(audit.DEBRIS) + list(audit.STAGE_BASED_EXCLUSION)
    say += {"false_lead": ["false lead", "confirmed"], "transient": ["recovered"]}.get(card.kind, [])
    if card.kind == "inconclusive":
        say.append("outside the catalog" if card.flavor == "outside_catalog" else "missing")
    if card.kind in ("single", "multi"):
        avoid.append("false lead")
    if card.kind == "transient":
        avoid.append("inconclusive")
    if card.outcome == "resolved":
        avoid += list(audit.HEDGES)
    if len(card.causes) == 2:
        (say if "second_stage" not in card.facts else avoid).append("not determined")
    return say, avoid


def _budget(card: Card, spec: Spec) -> tuple[int, int]:
    """Characters left for the model's three parts once headings, '- date:' prefixes and the Resolution are counted."""
    fixed = len(f"## Summary\n\n\n## Timeline\n\n\n## Evidence\n\n\n## Resolution\n{resolution_text(card, spec)}\n")
    fixed += TIMELINE_LINES * len(f"- {card.date}: ") + TIMELINE_LINES
    return MIN_BODY_CHARS - fixed + 20, MAX_BODY_CHARS - fixed - 20


def build_prompt(card: Card, facts: LlmFacts, spec: Spec) -> tuple[str, str]:
    low, high = _budget(card, spec)
    say, avoid = _kind_words(card)
    per_cause = 2 if len(card.causes) == 1 else 1
    task = {
        "record": {
            "kind": card.kind,
            "outcome": card.outcome,
            "severity": card.severity,
            "inconclusive_flavor": card.flavor or None,
            "slice": {"category": card.categories[0], "device": card.devices[0], "query_type": card.query_types[0]},
            "stage": stage_text(card.facts["stage"]),
            "confirmed_causes": _cause_notes(card, spec),
        },
        "figures": {
            key: {"value": value, "means": FIGURE_MEANING.get(key, key)}
            for key, value in card.facts.items()
            if NUMBER.search(value)
        },
        "evidence_readings": _readings(card, facts, spec),
        "ruled_out": _ruled_out(facts, spec),
        "decoy_change_logged_near_onset": facts.decoy.model_dump() if facts.decoy else None,
        "must": {
            "figures": required_numbers(card),
            "lowercase_words": required_words(card),
            "summary_mentions": [card.categories[0], card.devices[0], card.query_types[0]],
            "timeline_mentions_one_of": {rules.cause_label(spec, c): list(audit.MECHANISM_WORDS[c]) for c in card.causes},
            "evidence_cites_signal_ids": {
                "at_least_per_cause": per_cause if card.kind not in ("transient", "inconclusive") else 0
            },
            "contains": say,
            "never_contains": avoid,
        },
        "rules": [
            'Return {"summary": str, "timeline": [str, ...], "evidence": str}. The Resolution is written by '
            'code; do not write one.',
            "summary: one paragraph, at most 50 words. Name the slice (category, device, query type) and end "
            "by saying the history "
            "is only a hint, not evidence.",
            f"timeline: {TIMELINE_LINES} one-sentence lines, no dates and no list markers. Describe what "
            f"changed (the trigger), when "
            f"the alert fired and how it ended.",
            "evidence: one paragraph. State the stage drop with the figures, then cite the confirmed causes' readings by exact "
            "signal_id "
            "and describe each in words, then say why each ruled_out cause was excluded (its signal_id is NOT to be written).",
            f"Together the summary, timeline lines and evidence must be {low} to {high} characters.",
            "Digits may appear only in must.figures, each at least once, copied exactly. Never put a figure "
            "directly before a full "
            "stop or hyphen "
            "(follow it with a word, '%', ',' or ';'). Write every other quantity in words ('about five hours', 'roughly three "
            "times normal').",
            "Write each of must.lowercase_words somewhere in the text, in lowercase, with underscores or spaces. Plain ASCII, no "
            "markdown, no emoji.",
            "Cite only signal_ids listed in evidence_readings, and only when they are listed; never any other 'word.word' signal "
            "id.",
            "Vary your wording; do not reuse stock sentences such as 'Current telemetry must support any new diagnosis'.",
            "The decoy change (if any) is a harmless log entry suspected first; say it was a false lead only when the kind is "
            "false_lead.",
        ],
        "json_schema": Sections.model_json_schema(),
    }
    return SYSTEM, json.dumps(task, indent=1)


def assemble(card: Card, sections: Sections, spec: Spec, provenance: dict) -> str:
    timeline = "\n".join(f"- {card.date}: {_timeline_line(line)}" for line in sections.timeline)
    body = (
        f"## Summary\n{_clean(sections.summary)}\n\n## Timeline\n{timeline}\n\n## Evidence\n{_clean(sections.evidence)}\n\n"
        f"## Resolution\n{resolution_text(card, spec)}\n"
    )
    return front({**record_fields(card), **provenance}, card.facts) + body


def validate(card: Card, text: str, spec: Spec) -> list[str]:
    """The record checks every scripted record passes, with the vaguer messages replaced by ones a model can act on."""
    try:
        meta, body = parse_text(text)
    except ValueError as error:
        return [str(error)]
    errors = [e for e in check_record(meta, body, spec, True) if e != "fact number missing from body" and "token count" not in e]
    missing = [number for number in required_numbers(card) if number not in set(body_numbers(body))]
    if missing:
        errors.append(
            f"these figures must appear as stand-alone numbers: {missing} (a figure directly before a full "
            f"stop or hyphen does not "
            f"count)"
        )
    if len(body) > MAX_BODY_CHARS:
        errors.append(
            f"the record is {len(body)} characters, over the {MAX_BODY_CHARS} limit: shorten the summary, timeline or evidence"
        )
    if len(body) < MIN_BODY_CHARS:
        errors.append(
            f"the record is {len(body)} characters and needs at least {MIN_BODY_CHARS}: add detail to the timeline or evidence"
        )
    return errors + [f"{finding.rule}: {finding.message}" for finding in audit.audit_record(meta, body, spec)]


def _try(
    chat: Chat, system: str, prompt: str, card: Card, spec: Spec, provenance: dict, temperature: float
) -> tuple[str | None, str, list[str]]:
    reply = chat.complete(system, prompt, temperature=temperature, max_tokens=4096)
    try:
        sections = Sections.model_validate(parse_json(reply))
    except ValueError as error:  # includes JSON and pydantic validation errors
        return None, reply, [f"reply is not the requested JSON: {str(error)[:300]}"]
    text = assemble(card, sections, spec, provenance)
    return text, reply, validate(card, text, spec)


def narrate_card(
    card: Card,
    facts: LlmFacts,
    spec: Spec,
    chat: Chat,
    *,
    card_digest: str,
    repairs: int = 2,
    temperature: float = 0.8,
) -> tuple[str | None, Outcome]:
    system, user = build_prompt(card, facts, spec)
    provenance = {"generator": "llm", "model": chat.model, "card_sha256": card_digest}
    outcome, prompt = Outcome(card.id, "rejected"), user
    for attempt in range(1, repairs + 2):
        text, reply, errors = _try(chat, system, prompt, card, spec, provenance, temperature if attempt == 1 else 0.3)
        outcome.attempts, outcome.errors = attempt, errors
        if text is not None and not errors:
            outcome.status = "written"
            return text, outcome
        prompt = (
            f"{user}\n\nYour previous reply:\n{reply[:2500]}\n\nIt failed these checks; return the corrected "
            f"JSON object only:\n- "
            + "\n- ".join(errors[:12])
        )
    return None, outcome


def load_card_facts(path: Path) -> tuple[LlmFacts, str]:
    raw = path.read_text(encoding="utf-8")
    return LlmFacts.model_validate(json.loads(raw)["facts"]), hashlib.sha256(raw.encode()).hexdigest()[:16]


def targets(spec: Spec, cards_dir: Path, limit: int, ids: list[str] | None) -> list[Card]:
    """Only cards that exist in ``cards_dir`` can be narrated; explicit ids must all have a card."""
    available = {card.id: card for card in cards(spec) if (cards_dir / f"{card.id}.json").exists()}
    if ids:
        missing = [identifier for identifier in ids if identifier not in available]
        if missing:
            raise ValueError(f"no card in {cards_dir} for: {', '.join(missing)}")
        return [available[identifier] for identifier in ids]
    return select(list(available.values()), limit)


def narrate_cards(
    spec: Spec,
    chat: Chat,
    cards_dir: Path,
    out_dir: Path,
    *,
    limit: int,
    ids: list[str] | None = None,
    repairs: int = 2,
    force: bool = False,
    progress=print,
) -> list[Outcome]:
    def produce(card: Card) -> tuple[str | None, Outcome]:
        facts, digest = load_card_facts(cards_dir / f"{card.id}.json")
        return narrate_card(card, facts, spec, chat, card_digest=digest, repairs=repairs)

    destination = out_dir / "records" / "scripted"
    return run_batch(
        targets(spec, cards_dir, limit, ids), lambda card: destination / f"{card.id}.md", produce, force=force, progress=progress
    )
