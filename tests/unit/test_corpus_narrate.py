"""Model-written records: the prompt carries what a record needs, and the checks that judge scripted records judge these.

A scripted stand-in model writes its text only from the prompt's structured fields, so a brief that omits something a
record needs makes these tests fail. No network, no real model.
"""

import json
import re

import pytest

from rca.core.spec import get_spec
from rca.corpus import rules
from rca.corpus.cardschema import Decoy, LlmFacts, Reading, RuledOut
from rca.corpus.check import parse_text
from rca.corpus.facts import cards
from rca.corpus.generate import select
from rca.corpus.narrate import Sections, _timeline_line, assemble, build_prompt, narrate_card, narrate_cards, targets, validate
from rca.corpus.narrative import resolution_text

SPEC = get_spec()
CARDS = {card.id: card for card in cards(SPEC)}


def synthetic_facts(card) -> LlmFacts:
    """Readings as a card holds them: supporting ones for each confirmed cause, one excluding signal for the ruled-out cause."""
    usable = lambda cause: [s.id for s in SPEC.causes.cause[cause].signals if not s.id.startswith("text.")]  # noqa: E731
    signals = [Reading(id=signal, status="supports") for cause in card.causes for signal in usable(cause)[:3]]
    ruled_out = [RuledOut(cause=card.other, signal_id=usable(card.other)[0])] if card.other else []
    decoy = None
    if card.kind == "false_lead":
        decoy = Decoy(
            change_type=sorted(rules.blamed_change_types(SPEC, card.other))[0],
            minutes_before_onset=200,
            text="Updated a configuration entry in the affected area.",
        )
    return LlmFacts(signals=signals, ruled_out=ruled_out, decoy=decoy)


class ScriptedModel:
    """Writes compliant text from the task's structured fields; ``corrupt`` makes the first ``corrupt`` replies break a rule."""

    model = "scripted-test-model"

    def __init__(self, corrupt: int = 0, reply: str | None = None):
        self.prompts, self.corrupt, self.reply = [], corrupt, reply

    def complete(self, system, user, *, temperature, max_tokens):
        self.prompts.append(user)
        if self.reply is not None:
            return self.reply
        task = json.loads(user.split("\n\nYour previous reply:")[0])
        record, must = task["record"], task["must"]
        low, high = map(int, re.search(r"must be (\d+) to (\d+) characters", " ".join(task["rules"])).groups())
        slice_ = record["slice"]
        summary = (
            f"A {record['kind']} case in {slice_['category']} on {slice_['device']} for {slice_['query_type']} searches. "
            f"Notes: {'; '.join(must['contains']) or 'none'}. Treat this history as a hint, not evidence."
        )
        mechanism = [words[0] for words in must["timeline_mentions_one_of"].values()]
        figures = {key: item["value"] for key, item in task["figures"].items()}
        timeline = [f"A change involving {word} was applied to the shop." for word in mechanism] or [
            "Traffic dipped without any logged trigger."
        ]
        timeline += [
            f"The alert fired {figures['detect_minutes']} minutes after onset.",
            "Investigators compared the stages with their baselines.",
            "The incident was closed after the follow-up review.",
        ]
        figure_text = "; ".join(f"{task['figures'][key]['means']}: {value}" for key, value in figures.items())
        per_cause = must["evidence_cites_signal_ids"]["at_least_per_cause"]
        ids = [r["signal_id"] for readings in task["evidence_readings"].values() for r in readings[:per_cause]]
        ruled = " ".join(f"{item['cause']} was excluded." for item in task["ruled_out"])
        words = " ".join(must["lowercase_words"])
        evidence = f"Figures ({figure_text}); stage and setting words: {words}. Readings: {'; '.join(ids)}. {ruled}"
        while len(summary) + len(" ".join(timeline[:4])) + len(evidence) < low + 40:
            evidence += " Investigators reviewed the funnel stages and the change log in detail."
        if self.corrupt:
            self.corrupt -= 1
            evidence += " Exactly 777 widgets were affected."
        return json.dumps({"summary": summary, "timeline": timeline[:4], "evidence": evidence})


def run(card_id: str, model: ScriptedModel, **options):
    card = CARDS[card_id]
    return narrate_card(card, synthetic_facts(card), SPEC, model, card_digest="abc123", **options)


def test_a_compliant_model_passes_the_real_check_and_audit_for_every_kind():
    chosen = select(list(CARDS.values()), 40)
    assert {card.kind for card in chosen} == {"single", "multi", "false_lead", "transient", "inconclusive"}
    for card in chosen:
        text, outcome = run(card.id, ScriptedModel())
        assert outcome.status == "written" and outcome.attempts == 1, (card.id, card.kind, outcome.errors)
        meta, body = parse_text(text)
        assert meta["generator"] == "llm" and meta["model"] == "scripted-test-model" and meta["card_sha256"] == "abc123"
        assert body.endswith(resolution_text(card, SPEC))  # the Resolution stays code-owned and spec-bound


def test_a_wrong_reply_is_repaired_with_the_exact_errors_and_the_previous_reply():
    model = ScriptedModel(corrupt=1)
    text, outcome = run("inc-0001", model)
    assert outcome.status == "written" and outcome.attempts == 2
    assert "unlisted metric number in body: ['777']" in model.prompts[1] and "Exactly 777 widgets" in model.prompts[1]
    assert "777" not in text


def test_a_model_that_keeps_breaking_a_rule_is_rejected_and_nothing_is_returned():
    text, outcome = run("inc-0001", ScriptedModel(corrupt=9), repairs=2)
    assert text is None and (outcome.status, outcome.attempts) == ("rejected", 3) and "777" in " ".join(outcome.errors)


def test_a_reply_that_is_not_the_requested_json_is_an_error_not_a_crash():
    text, outcome = run("inc-0001", ScriptedModel(reply="I cannot do that."), repairs=0)
    assert text is None and "not the requested JSON" in outcome.errors[0]


def test_figures_before_a_full_stop_are_named_in_the_feedback():
    card = CARDS["inc-0001"]
    sections = Sections(
        summary="A single case. Treat as a hint, not evidence, in apparel on ios for tail searches.",
        timeline=["The payment route was switched.", "Alert fired.", "Compared."],
        evidence=f"Checkout fell to {card.facts['observed_rate']}. " + "x " * 60,
    )
    errors = validate(card, assemble(card, sections, SPEC, {}), SPEC)
    assert any("stand-alone numbers" in error and "does not count" in error for error in errors)


def test_the_prompt_never_hands_over_a_signal_id_of_a_cause_the_record_does_not_name():
    for card in (c for c in CARDS.values() if c.other):
        facts = synthetic_facts(card)
        user = build_prompt(card, facts, SPEC)[1]
        assert facts.ruled_out[0].signal_id not in user, card.id  # G8: citing it would be a blocker


def test_code_owns_the_timeline_prefix_and_typography():
    assert (
        _timeline_line("- 2025-09-19: The ranker \u2014 not the feed \u2014 changed.") == "The ranker - not the feed - changed."
    )
    assert _timeline_line("2025-09-19 Alert fired.") == "Alert fired."


def test_only_cards_that_exist_can_be_narrated(tmp_path):
    (tmp_path / "inc-0001.json").write_text("{}")
    assert [card.id for card in targets(SPEC, tmp_path, 10, None)] == ["inc-0001"]
    with pytest.raises(ValueError, match="no card in .* for: inc-0002"):
        targets(SPEC, tmp_path, 10, ["inc-0001", "inc-0002"])


def test_narrate_cards_writes_records_and_resumes(tmp_path):
    cards_dir, out = tmp_path / "cards", tmp_path / "out"
    cards_dir.mkdir()
    for identifier in ("inc-0001", "inc-0003"):
        facts = synthetic_facts(CARDS[identifier]).model_dump()
        (cards_dir / f"{identifier}.json").write_text(json.dumps({"facts": facts}))
    first = narrate_cards(SPEC, ScriptedModel(), cards_dir, out, limit=10, progress=lambda _: None)
    assert [o.status for o in first] == ["written", "written"]
    assert sorted(p.name for p in (out / "records" / "scripted").glob("*.md")) == ["inc-0001.md", "inc-0003.md"]
    again = narrate_cards(SPEC, ScriptedModel(), cards_dir, out, limit=10, progress=lambda _: None)
    assert [o.status for o in again] == ["skipped", "skipped"]
