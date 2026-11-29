"""Promotion: staged model-written records replace scripted ones only while the whole merged corpus stays valid."""

import json
import shutil
from pathlib import Path

import pytest
from tests.unit.test_corpus_narrate import CARDS, SPEC, ScriptedModel, synthetic_facts

from rca.core.spec import REPO_ROOT
from rca.corpus.audit import audit
from rca.corpus.author import record
from rca.corpus.check import check, parse
from rca.corpus.generate import select
from rca.corpus.narrate import narrate_cards
from rca.corpus.promote import promote


@pytest.fixture(scope="module")
def staged(tmp_path_factory) -> tuple[Path, list[str]]:
    base = tmp_path_factory.mktemp("staged")
    chosen = select(list(CARDS.values()), 12)
    (base / "cards").mkdir()
    for card in chosen:
        (base / "cards" / f"{card.id}.json").write_text(json.dumps({"facts": synthetic_facts(card).model_dump()}))
    results = narrate_cards(SPEC, ScriptedModel(), base / "cards", base / "out", limit=12, progress=lambda _: None)
    assert all(r.status == "written" for r in results)
    return base / "out", sorted(card.id for card in chosen)


@pytest.fixture
def root(tmp_path) -> Path:
    """The real corpus with every scripted record put back to its deterministic text.

    The committed corpus holds a growing number of model-written records; these tests must not depend on which ones.
    """
    shutil.copytree(REPO_ROOT / "corpus", tmp_path / "corpus", ignore=shutil.ignore_patterns("cards*", "audit"))
    for identifier, card in CARDS.items():
        (tmp_path / "corpus" / "records" / "scripted" / f"{identifier}.md").write_text(record(card, SPEC))
    return tmp_path / "corpus"


def _llm_written(root: Path, identifier: str) -> bool:
    return parse(root / "records" / "scripted" / f"{identifier}.md")[0].get("generator") == "llm"


def test_promotion_leaves_a_corpus_that_passes_every_check_and_audit(staged, root):
    out, ids = staged
    result = promote(SPEC, root, out)
    assert result.problems == [] and sorted(result.promoted + list(result.kept)) == ids
    assert result.promoted, "the scripted model's records should mostly survive the cross-record rules"
    assert check(root, SPEC) == [] and not any(audit(root, SPEC).values())
    assert all(_llm_written(root, identifier) for identifier in result.promoted)
    for identifier in result.kept:  # a record that could not be promoted is the deterministic one, byte for byte
        assert (root / "records" / "scripted" / f"{identifier}.md").read_text() == record(CARDS[identifier], SPEC)


def test_a_staged_record_that_breaks_a_rule_is_put_back_and_the_rest_still_promote(staged, root, tmp_path):
    out, ids = staged
    broken = tmp_path / "out"
    shutil.copytree(out, broken)
    victim = broken / "records" / "scripted" / f"{ids[0]}.md"
    victim.write_text(
        victim.read_text().replace(CARDS[ids[0]].facts["observed_rate"], "1.11")
    )  # a figure the facts table does not hold
    result = promote(SPEC, root, broken)
    assert ids[0] in result.kept and not _llm_written(root, ids[0])
    assert result.problems == [] and len(result.promoted) >= len(ids) - 3
    assert check(root, SPEC) == [] and not any(audit(root, SPEC).values())


def test_a_problem_no_record_can_be_blamed_for_copies_nothing(staged, root):
    out, ids = staged
    before = {p.name: p.read_text() for p in (root / "records" / "scripted").glob("*.md")}
    next((root / "reference").glob("*.md")).unlink()
    result = promote(SPEC, root, out)
    assert result.problems and result.promoted == []
    assert {p.name: p.read_text() for p in (root / "records" / "scripted").glob("*.md")} == before
