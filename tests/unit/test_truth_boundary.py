"""The truth stays sealed: nothing the investigator reaches imports it, and nothing published carries it (plan step 2)."""

import re
import sqlite3
from pathlib import Path

import pytest

from rca.core.spec import load_spec

SRC = Path(__file__).resolve().parents[2] / "src" / "rca"
# The only code that may touch the sealed truth: the store itself, the operator that writes it, the app that builds the operator
# and (step 11) the scorer. The fault knobs deliberately do not: they only change the shop.
ALLOWED = {"truth", "shop/operator.py", "shop/app.py", "harness/scoring.py"}
IMPORTS_TRUTH = re.compile(r"^\s*(from rca\.truth|import rca\.truth|from rca import .*\btruth\b)", re.MULTILINE)
SPEC = load_spec()
LEAK = SPEC.artifacts.leakage
CHANGE_NOTE_FORBIDDEN = re.compile(r"\b(fault|injected|truth|root cause)\b|TRUTH-|CL-\d{2}|RC-\d{4}", re.IGNORECASE)


def test_only_the_allowed_modules_import_the_truth():
    offenders = []
    for path in SRC.rglob("*.py"):
        relative = path.relative_to(SRC).as_posix()
        if any(relative == a or relative.startswith(a + "/") for a in ALLOWED):
            continue
        if IMPORTS_TRUTH.search(path.read_text(encoding="utf-8")):
            offenders.append(relative)
    assert offenders == []


@pytest.fixture
def after_every_incident(world, operator):
    """The published side after every incident of the checklist has been injected once."""
    for incident in operator.incidents():
        operator.inject(incident["id"])
        world.clock.advance(3 * 3600)
        operator.tick()
        operator.reset()
    return world


def test_published_tables_are_only_the_published_ones(after_every_incident, world):
    names = {r[0] for r in sqlite3.connect(world.telemetry.path).execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert names == {"change_log", "config_versions", "data_quirks", "text_artifacts"}
    assert not names & {"incidents", "injections", "scheduled", "artifact_truth"}


def test_the_artifact_rows_carry_no_group_role_or_cause(after_every_incident, world):
    columns = [r[1] for r in sqlite3.connect(world.telemetry.path).execute("PRAGMA table_info(text_artifacts)")]
    assert columns == ["id", "ts", "kind", "source", "text"]


def test_no_artifact_uses_a_forbidden_word_or_pattern(after_every_incident, world):
    rows = world.telemetry.artifacts()
    assert len(rows) > 30
    for _, _, kind, source, text in rows:
        assert source == SPEC.artifacts.sources[kind]
        for word in LEAK.forbidden_words:
            assert not re.search(rf"\b{re.escape(word)}\b", text, re.IGNORECASE), (word, text)
        for pattern in LEAK.forbidden_patterns:
            assert not re.search(pattern, text), (pattern, text)
        assert "{" not in text, f"a placeholder was left unfilled: {text}"


def test_no_change_log_note_gives_away_that_something_was_injected(after_every_incident, world):
    changes = world.telemetry.changes()
    assert len(changes) > 15
    for change in changes:
        assert not CHANGE_NOTE_FORBIDDEN.search(f"{change.note} {change.author} {change.target}"), change


def test_no_published_value_contains_a_truth_id(after_every_incident, world):
    raw = Path(world.telemetry.path).read_bytes()
    assert b"TRUTH-" not in raw
