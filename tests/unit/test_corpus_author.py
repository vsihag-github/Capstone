"""Corpus authoring invariants, including failure cases (no claim of human review)."""

import re
from collections import Counter
from pathlib import Path

import pytest

from rca.core.spec import get_spec
from rca.corpus.author import record, reference, write_drafts
from rca.corpus.check import _check_record, _check_reference, parse
from rca.corpus.facts import cards, spec_hash

ROOT = Path(__file__).resolve().parents[2]


def test_scenario_card_mix_and_seed():
    spec = get_spec()
    batch = cards(spec)
    assert Counter(card.kind for card in batch) == {
        "single": 630,
        "multi": 150,
        "inconclusive": 120,
        "transient": 50,
        "false_lead": 50,
    }
    assert batch == cards(spec)
    assert len({card.change_ids for card in batch}) == 1000
    assert all(card.date < spec.documents.corpus.scoring_not_before for card in batch)
    assert len(spec_hash(ROOT / "spec")) == 64


def test_authoring_does_not_replace_an_edited_draft(tmp_path):
    spec = get_spec()
    write_drafts(tmp_path, spec)
    assert len(list((tmp_path / "records/scripted").glob("*.md"))) == 1000
    target = tmp_path / "records/scripted/inc-0001.md"
    target.write_text("team edit")
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_drafts(tmp_path, spec)
    assert target.read_text() == "team edit"


def test_injected_invalid_record_fails_schema_and_numeric_checks():
    spec = get_spec()
    meta, body = parse(ROOT / "corpus/records/scripted/inc-0001.md")
    invalid = body.replace("## Resolution", "## Other") + " A fabricated 9876% claim."
    errors = _check_record(meta, invalid, spec, True)
    assert any("sections" in error for error in errors)
    assert any("unlisted metric" in error for error in errors)
    meta["change_ids"] = ["RC-9001"]
    assert any("change id" in error for error in _check_record(meta, body, spec, True))


def test_reference_checklist_and_facts_are_spec_driven():
    spec = get_spec()
    for row in spec.documents.document:
        meta, body = parse(ROOT / "corpus/reference" / f"{row.id}.md")
        assert not _check_reference(meta, body, row, spec)
        assert reference(row, spec).startswith("+++")
        if row.cause:
            meta["checklist"] = []
            assert any("checklist" in error for error in _check_reference(meta, body, row, spec))
        elif row.kind != "runbook":
            meta["facts"]["spec_value"] = "{}"
            assert any("facts differ" in error for error in _check_reference(meta, body, row, spec))


def test_record_render_is_deterministic():
    spec = get_spec()
    card = cards(spec)[0]
    assert record(card, spec) == record(card, spec)


def test_full_draft_passes_and_full_gate_requires_team():
    from rca.corpus.check import check

    spec = get_spec()
    assert check(ROOT / "corpus", spec) == []
    assert check(ROOT / "corpus", spec, require_handwritten=True) == ["missing team-authored records: 50"]


def test_missing_document_and_future_date_are_detected(tmp_path):
    from rca.corpus.check import check

    spec = get_spec()
    write_drafts(tmp_path, spec)
    target = tmp_path / "records/scripted/inc-0001.md"
    original = target.read_text()
    target.write_text(re.sub(r'date = "20\d\d', 'date = "2027', original, count=1))  # whatever year the record has
    assert any("future or out-of-range date" in error for error in check(tmp_path, spec))
    target.unlink()
    assert any("missing scripted records" in error for error in check(tmp_path, spec))
