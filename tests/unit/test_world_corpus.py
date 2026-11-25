"""The full agent gets the shared document index through its world handle (else `search_docs` is unavailable: no retrieval)."""

import sqlite3
from datetime import datetime
from pathlib import Path

from rca.core.spec import load_spec
from rca.harness.worlds import WorldHandle, WorldProvider


def telemetry_folder(tmp_path: Path) -> Path:
    folder = tmp_path / "world"
    folder.mkdir()
    sqlite3.connect(folder / "telemetry.db").close()
    return folder


def test_a_world_handle_hands_the_shared_corpus_to_the_tool_context(tmp_path):
    corpus = tmp_path / "corpus.db"
    corpus.write_bytes(b"")
    handle = WorldHandle(telemetry_folder(tmp_path), load_spec(), datetime(2026, 10, 1), None, corpus)
    context = handle.tool_context(None)
    try:
        assert context.corpus_path == corpus
    finally:
        context.telemetry.close()


def test_without_a_corpus_the_context_has_none(tmp_path):
    handle = WorldHandle(telemetry_folder(tmp_path), load_spec(), datetime(2026, 10, 1), None)
    context = handle.tool_context(None)
    try:
        assert context.corpus_path is None
    finally:
        context.telemetry.close()


def test_the_provider_finds_the_index_named_or_none(tmp_path):
    index = tmp_path / "corpus.db"
    index.write_bytes(b"")
    base = tmp_path / "base"
    base.mkdir()
    assert WorldProvider(base, corpus=index).corpus == index
    assert WorldProvider(base, corpus=tmp_path / "missing.db").corpus is None
