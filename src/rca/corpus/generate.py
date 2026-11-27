"""LLM-written fact cards for the scripted incidents.

Code decides *what* to generate (the existing deterministic cards are the coverage targets: kind, causes, slice, stage,
headline change, ids, dates). The model writes only the evidence readings, the ruled-out cause and the decoy. The spec
then judges the result (``cardcheck``); a failing card is sent back with the exact errors, and rejected after the retries.
A written card is a *draft*: nothing here marks a card as reviewed (see corpus/REVIEW.md).
"""

import hashlib
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from itertools import zip_longest
from pathlib import Path

from rca.core.spec import Spec
from rca.corpus import cardcheck, cardhints, rules
from rca.corpus.cardschema import LlmFacts
from rca.corpus.facts import Card, cards
from rca.corpus.llm import Chat, parse_json

SYSTEM = (
    "You write the structured FACTS of one synthetic past incident from an online shop's search funnel, as one JSON object. "
    "You do not write prose. Use only the signal ids, cause names and change types listed in the task. "
    "Relative changes are fractions (0.14 means 14%). A reading with status 'supports' must satisfy every test listed for "
    "that signal; a 'contradicts' reading must satisfy the contradicts tests. Log-based signals use logged_change "
    "(the change type seen in the window) instead of numbers. Reply with the JSON object only."
)
KIND_RULES = {
    "single": "Give at least two 'supports' readings for the confirmed cause, drawn from different signals. Include every critical signal.",
    "false_lead": "Same as single, and also give a decoy: a harmless change of the kind the ruled-out cause would be blamed for.",
    "multi": "Give at least one 'supports' reading for each confirmed cause. Include every critical signal of each.",
    "transient": "The dip recovered. Return empty signals, empty ruled_out and decoy null.",
    "inconclusive": "No cause was confirmed. Return empty 'signals'. Rule out the named cause in 'ruled_out' with one of its own signals.",
}


@dataclass
class Outcome:
    card_id: str
    status: str  # written | rejected | skipped | error
    attempts: int = 0
    errors: list[str] = field(default_factory=list)


def _signal_brief(spec: Spec, cause: str) -> list[dict]:
    brief = []
    for signal in spec.causes.cause[cause].signals:
        if signal.id.startswith("text."):
            continue
        thresholds = spec.thresholds.signals.get(signal.id, {})
        brief.append({
            "id": signal.id,
            "critical": signal.critical,
            "supports_when": signal.supports,
            "contradicts_when": signal.contradicts,
            "supports_tests": {k: f"{op} {lim}" for k, (op, lim) in cardhints.tests_for(thresholds, "supports").items()},
            "contradicts_tests": {k: f"{op} {lim}" for k, (op, lim) in cardhints.tests_for(thresholds, "contradicts").items()},
            "log_change_types": thresholds.get("change_types"),
        })
    return brief


def _headlines(card: Card) -> list[dict]:
    """Every funnel stage the card reports, with its own change: a pair can move two stages by different amounts."""
    facts = card.facts
    rows = [{"stage": facts["stage"], "setting": facts["setting"], "relative_drop_percent": facts["change_percent"]}]
    if "second_stage" in facts:
        rows.append({"stage": facts["second_stage"], "setting": facts["second_setting"], "relative_drop_percent": facts["second_change_percent"]})
    for row in rows:  # readings use fractions, the card headline is a percent: hand over the exact number to avoid a unit slip
        row["required_drop_measure"] = round(int(row["relative_drop_percent"]) / 100, 2)
    return rows


def _decoy_rules(card: Card, spec: Spec) -> dict | None:
    if card.kind != "false_lead":
        return None
    low, high = cardhints.decoy_minutes_range(spec)
    return {
        "change_type_must_be_one_of": sorted(rules.blamed_change_types(spec, card.other)),
        "minutes_before_onset": f"{low}..{high}; use {cardhints.decoy_minutes_hint(card, spec)}",
        "text": "the change-log entry itself, at most 160 characters: a neutral description of what changed. No verdict "
        "(never say it had no impact or was successful) and no timing words (no 'same day', no 'incident window').",
    }


def build_prompt(card: Card, spec: Spec) -> tuple[str, str]:
    hints, not_applicable = cardhints.value_hints(card, spec)
    task = {
        "kind": card.kind,
        "confirmed_causes": list(card.causes),
        "rule_out": card.other or None,
        "flavor": card.flavor or None,
        "slice": {"category": card.categories[0], "device": card.devices[0], "query_type": card.query_types[0]},
        "headlines": _headlines(card),
        "instruction": KIND_RULES[card.kind],
        "where_things_go": (
            "'signals' holds readings ONLY for signal ids in confirmed_signals. 'ruled_out' holds exactly one entry for the rule_out "
            "cause, using one signal id from rule_out_signals (read as contradicting that cause). Never put a rule_out_signals id in "
            "'signals'. For a stage-drop signal at a stage listed in headlines, measures.drop must equal that stage's "
            "required_drop_measure. Take every measure value from value_hints (rounding is fine; do not pick your own numbers, "
            "and give no measure that is not in value_hints). Signals in not_applicable_signals get status 'missing' and no measures."
        ),
        "value_hints": hints,
        "not_applicable_signals": not_applicable,
        "decoy_rules": _decoy_rules(card, spec),
        "confirmed_signals": {cause: _signal_brief(spec, cause) for cause in card.causes},
        "rule_out_signals": _signal_brief(spec, card.other) if card.other else [],
        "change_types": spec.changes.types.all,
        "json_schema": LlmFacts.model_json_schema(),
    }
    return SYSTEM, json.dumps(task, indent=1)


def _try(chat: Chat, system: str, user: str, card: Card, spec: Spec, temperature: float) -> tuple[LlmFacts | None, list[str]]:
    try:
        facts = LlmFacts.model_validate(parse_json(chat.complete(system, user, temperature=temperature, max_tokens=4096)))
    except ValueError as error:  # includes JSON and pydantic validation errors
        return None, [f"reply is not valid card JSON: {str(error)[:300]}"]
    return facts, cardcheck.validate(card, facts, spec)


def generate_card(card: Card, spec: Spec, chat: Chat, *, repairs: int = 2, temperature: float = 0.8) -> tuple[LlmFacts | None, Outcome, str]:
    system, user = build_prompt(card, spec)
    digest = hashlib.sha256((system + user).encode()).hexdigest()
    outcome = Outcome(card.id, "rejected")
    prompt = user
    for attempt in range(1, repairs + 2):
        facts, errors = _try(chat, system, prompt, card, spec, temperature if attempt == 1 else 0.2)
        outcome.attempts, outcome.errors = attempt, errors
        if facts is not None and not errors:
            outcome.status = "written"
            return facts, outcome, digest
        prompt = user + "\n\nYour previous reply failed these checks; return a corrected JSON object only:\n- " + "\n- ".join(errors[:12])
    return None, outcome, digest


def select(targets: list[Card], limit: int) -> list[Card]:
    """Round-robin over (kind, lead cause) so a small pilot still covers every kind and cause."""
    groups: dict[tuple, list[Card]] = {}
    for card in targets:
        groups.setdefault((card.kind, card.causes[:1]), []).append(card)
    interleaved = [card for row in zip_longest(*groups.values()) for card in row if card is not None]
    return interleaved[:limit]


def card_record(card: Card, facts: LlmFacts, outcome: Outcome, digest: str, model: str) -> dict:
    return {
        "target": asdict(card),
        "facts": facts.model_dump(),
        "provenance": {
            "generator": "llm",
            "model": model,
            "attempts": outcome.attempts,
            "prompt_sha256": digest,
            "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        },
        "review": {"status": "draft"},
    }


def chosen(spec: Spec, limit: int, ids: list[str] | None) -> list[Card]:
    """Explicit ids win (and must all exist); otherwise a stratified pilot of ``limit`` cards."""
    if not ids:
        return select(cards(spec), limit)
    by_id = {card.id: card for card in cards(spec)}
    unknown = [identifier for identifier in ids if identifier not in by_id]
    if unknown:
        raise ValueError(f"unknown card id(s): {', '.join(unknown)}")
    return [by_id[identifier] for identifier in ids]


MAX_CONSECUTIVE_ERRORS = 3  # endpoint failures in a row before the run stops instead of hammering it


def run_batch(
    targets: list[Card], path_of: Callable[[Card], Path], produce: Callable[[Card], tuple[str | None, Outcome]], *,
    force: bool = False, progress=print,
) -> list[Outcome]:
    """Run ``produce`` for each card that has no output yet, write what it returns, and stop early if the endpoint is down."""
    results, consecutive_errors = [], 0
    for card in targets:
        path = path_of(card)
        if path.exists() and not force:
            results.append(Outcome(card.id, "skipped"))
            continue
        try:
            text, outcome = produce(card)
        except RuntimeError as error:  # transport or HTTP failure after the client's own retries: not a content defect
            consecutive_errors += 1
            results.append(Outcome(card.id, "error", errors=[str(error)]))
            progress(f"{card.id} {card.kind:<12} error: {error}")
            if consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                progress(f"stopping: {consecutive_errors} endpoint errors in a row. Re-run the same command to resume; finished work is kept.")
                break
            continue
        consecutive_errors = 0
        if text is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        progress(f"{card.id} {card.kind:<12} {outcome.status} after {outcome.attempts} attempt(s)" + (f": {outcome.errors[:2]}" if outcome.errors else ""))
        results.append(outcome)
    return results


def generate_cards(
    spec: Spec, chat: Chat, out_dir: Path, *, limit: int, repairs: int = 2, force: bool = False, ids: list[str] | None = None, progress=print,
) -> list[Outcome]:
    def produce(card: Card) -> tuple[str | None, Outcome]:
        facts, outcome, digest = generate_card(card, spec, chat, repairs=repairs)
        text = json.dumps(card_record(card, facts, outcome, digest, chat.model), indent=1, sort_keys=True) + "\n" if facts else None
        return text, outcome

    return run_batch(chosen(spec, limit, ids), lambda card: out_dir / f"{card.id}.json", produce, force=force, progress=progress)
