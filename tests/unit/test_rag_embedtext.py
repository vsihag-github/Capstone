"""Incident text is embedded without its slice; the agent still sees the slice. Offline: a fake encoder, the real corpus."""

import re
import sqlite3
from pathlib import Path

import pytest
from tests.unit.test_rag_index import FakeEncoder

from rca.rag import index as index_module
from rca.rag.embedtext import slice_vocabulary, strip_slices
from rca.rag.index import build_index, corpus_version, document_chunks, incident_summary, parse_document

VOCAB = slice_vocabulary()
RECORDS = sorted(Path("corpus/records/scripted").glob("inc-*.md"))
SLICE_WORD = re.compile(r"\b(?:" + "|".join(sorted(VOCAB)) + r")\b", re.IGNORECASE)


def test_vocabulary_is_the_specs_closed_set():
    assert {"home", "apparel", "electronics", "beauty", "toys", "web", "ios", "android", "head", "torso", "tail"} == VOCAB


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Past click share investigation in apparel", "Past click share investigation"),
        (
            "A prior single-cause case covered toys on android for torso searches. Click share fell.",
            "A prior single-cause case covered searches. Click share fell.",
        ),
        ("Checkout fell on iOS, and web held", "Checkout fell, and held"),
        ("Radios and the iosif widget are unrelated.", "Radios and the iosif widget are unrelated."),  # whole words only
        ("All categories were affected.", "All categories were affected."),  # "all" is a placeholder, not a slice
    ],
)
def test_strip_slices(text, expected):
    assert strip_slices(text, VOCAB) == expected


def test_strip_is_idempotent_and_case_insensitive():
    once = strip_slices("IOS and Android users on HOME", VOCAB)
    assert strip_slices(once, VOCAB) == once and "ios" not in once.lower()


def test_a_record_own_slice_values_are_stripped_even_when_not_in_the_spec():
    assert strip_slices("Stock unavailable on mobile in shoes", ["mobile", "shoes", "all"]) == "Stock unavailable"
    assert strip_slices("All items", ["all"]) == "All items"


def _twin(metadata: dict, body: str, slice_: tuple[str, str, str]) -> tuple[dict, str]:
    """The same incident on another slice: every slice word swapped in the title, the Summary and the metadata."""
    own = (metadata["categories"][0], metadata["devices"][0], metadata["query_types"][0])
    swap = lambda text: re.sub(r"\b(" + "|".join(own) + r")\b", lambda m: slice_[own.index(m.group(1))], text)  # noqa: E731
    twin = dict(metadata, title=swap(metadata["title"]), categories=[slice_[0]], devices=[slice_[1]], query_types=[slice_[2]])
    return twin, swap(body)


def test_the_same_incident_on_another_slice_embeds_identically():
    """The point of the whole change: slice must not move the vector."""
    metadata, body = parse_document(RECORDS[0])
    twin, twin_body = _twin(metadata, body, ("toys", "android", "head"))
    assert metadata["devices"] != twin["devices"] or metadata["categories"] != twin["categories"]
    assert incident_summary(metadata, body) != incident_summary(twin, twin_body)  # the agent still sees the difference
    assert document_chunks(metadata, body) == document_chunks(twin, twin_body)  # the embedded text does not


def test_every_scripted_record_embeds_slice_free_and_readable():
    assert len(RECORDS) == 450
    for path in RECORDS:
        metadata, body = parse_document(path)
        text = document_chunks(metadata, body)[0][1]
        assert not SLICE_WORD.search(text), path.stem
        assert "  " not in text and not re.search(r"\b(?:in|on|for|within|across|from)\s*(?:\n|$)", text), path.stem
        assert len(text) > 80 and text.splitlines()[0].startswith("Past "), path.stem  # title survives
        for cause in metadata["causes"]:
            assert cause == "none" or cause in text, path.stem  # the cause label is still embedded


def test_stage_words_survive_the_strip():
    kept = 0
    for path in RECORDS:
        metadata, body = parse_document(path)
        stage = metadata["facts"]["stage"].replace("_", " ")
        kept += stage in document_chunks(metadata, body)[0][1].lower() or metadata["facts"]["stage"] == "overall_kpi"
    assert kept == 450


def test_build_index_embeds_slice_free_text_but_stores_what_the_agent_sees(tmp_path):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    metadata, body = parse_document(RECORDS[0])
    (corpus / "inc.md").write_text(RECORDS[0].read_text(encoding="utf-8"), encoding="utf-8")
    database = tmp_path / "index.db"
    build_index(corpus, database, FakeEncoder())
    with sqlite3.connect(database) as db:
        chunk, summary = db.execute("SELECT c.text, d.summary FROM chunks c JOIN docs d ON d.id = c.doc_id").fetchone()
        hits_on_device = db.execute(
            "SELECT count(*) FROM chunks_fts WHERE chunks_fts MATCH ?", (metadata["devices"][0],)
        ).fetchone()[0]
    assert not SLICE_WORD.search(chunk)
    assert metadata["devices"][0] in summary and metadata["categories"][0] in summary  # unchanged for display and the fallback
    assert hits_on_device == 0  # keyword search no longer matches an incident by its device


def test_changing_the_chunking_changes_the_corpus_version(tmp_path, monkeypatch):
    (tmp_path / "doc.md").write_text(RECORDS[0].read_text(encoding="utf-8"), encoding="utf-8")
    before = corpus_version([tmp_path / "doc.md"], tmp_path)
    monkeypatch.setattr(index_module, "CHUNKING", "something-else")
    assert corpus_version([tmp_path / "doc.md"], tmp_path) != before
