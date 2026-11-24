"""The semantic audit (corpus/AUDIT_GUIDELINES.md): the shipped corpus is clean and each rule really catches its defect."""

from pathlib import Path

import pytest

from rca.core.spec import get_spec
from rca.corpus import rules
from rca.corpus.audit import audit, audit_record
from rca.corpus.check import parse
from rca.corpus.facts import cards

ROOT = Path(__file__).resolve().parents[2]
RECORDS = ROOT / "corpus" / "records" / "scripted"


def _first(kind: str, cause: str | None = None) -> Path:
    for card in cards(get_spec()):
        if card.kind == kind and (cause is None or card.causes[0] == cause):
            return RECORDS / f"{card.id}.md"
    raise LookupError(kind)


def _rules(path: Path, mutate=None, body_edit=None) -> set[str]:
    meta, body = parse(path)
    if mutate:
        mutate(meta)
    if body_edit:
        body = body_edit(body)
    return {finding.rule for finding in audit_record(meta, body, get_spec())}


def test_shipped_scripted_corpus_has_no_findings():
    results = audit(ROOT / "corpus", get_spec())
    assert len(results) == 450
    assert {doc: findings for doc, findings in results.items() if findings} == {}


def test_cards_respect_the_spec_derived_rules():
    spec = get_spec()
    for card in cards(spec):
        percent = int(card.facts["change_percent"])
        assert card.facts["stage"] in rules.stages()
        if card.kind == "transient":
            assert card.severity == "minor" and percent <= rules.TRANSIENT_MAX_PERCENT
        for cause in card.causes[:1]:
            assert percent <= rules.cause_cap(spec, cause) or len(card.causes) == 2
        if "android_share" in card.facts.values():
            assert card.devices == ("android",)


@pytest.mark.parametrize(
    ("rule", "mutate"),
    [
        ("G1", lambda m: m["facts"].update(stage="checkout_start")),
        ("G2", lambda m: m["facts"].update(setting="not_a_knob")),
        ("G3", lambda m: m["facts"].update(baseline_rate="8.8", observed_rate="5.63", change_percent="36")),
        ("G5", lambda m: m["facts"].update(change_percent="95", observed_rate="1.00")),
        ("G6", lambda m: m.update(severity="critical")),
    ],
)
def test_fact_rules_detect_injected_defects(rule, mutate):
    path = _first("single", "inventory")
    assert rule in _rules(path, mutate)


def test_narrative_rules_detect_injected_defects():
    single = _first("single", "ranking")
    assert "G11" in _rules(single, body_edit=lambda b: b.replace("ranker_config_rollback", "payment_route_switch"))
    assert "G8" in _rules(single, body_edit=lambda b: b.replace("ranking.", "latency."))
    assert "G13" in _rules(single, body_edit=lambda b: b + "\nThe case remains unresolved.")
    assert "G14" in _rules(single, body_edit=lambda b: b + " unknown was not established")
    assert "G7" in _rules(single, body_edit=lambda b: b.replace("ranker", "widget").replace("relevance", "widget"))


def test_kind_semantics_are_enforced():
    transient = _first("transient")
    assert "G12" in _rules(transient, body_edit=lambda b: b.replace("recovered", "stalled"))
    false_lead = _first("false_lead")
    assert "G12" in _rules(false_lead, body_edit=lambda b: b.replace("false lead", "red herring"))
    pair = next(
        RECORDS / f"{card.id}.md" for card in cards(get_spec()) if card.kind == "multi" and "second_stage" not in card.facts
    )
    assert "G9" in _rules(pair, body_edit=lambda b: b.replace("not determined", "obvious"))
