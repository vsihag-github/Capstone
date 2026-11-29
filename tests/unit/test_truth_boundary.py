"""The truth stays sealed: nothing the investigator reaches imports it, and nothing published carries it (plan step 2)."""

import re
import sqlite3
from pathlib import Path

import pytest

from boundary import violations
from rca.core.constants import INJECTION_SETTLE_MINUTES
from rca.core.spec import load_spec

SRC = Path(__file__).resolve().parents[2] / "src" / "rca"
SPEC = load_spec()
LEAK = SPEC.artifacts.leakage
CHANGE_NOTE_FORBIDDEN = re.compile(r"\b(fault|injected|truth|root cause)\b|TRUTH-|CL-\d{2}|RC-\d{4}", re.IGNORECASE)


def test_the_real_source_tree_respects_the_boundary():
    assert violations(SRC) == []


def make_tree(root: Path, files: dict[str, str]) -> Path:
    for relative, text in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


@pytest.mark.parametrize(
    "relative,text,expected",
    [
        ("agent/loop.py", "from rca.truth.store import TruthStore\n", "agent/loop.py: imports rca.truth"),
        ("tools/funnel.py", "import rca.truth\n", "tools/funnel.py: imports rca.truth"),
        ("detector/run.py", "from rca import truth\n", "detector/run.py: imports rca.truth"),
        ("rag/search.py", "DB = 'data/truth.db'\n", "rag/search.py: mentions 'truth.db'"),
        ("remediation/exec.py", "url = base + '/operator/reset'\n", "remediation/exec.py: mentions '/operator'"),
        ("console/panel.py", "client.post('/operator/inject')\n", "console/panel.py: mentions '/operator'"),
        ("shop/search.py", "from rca.truth.store import TruthStore\n", "shop/search.py: imports rca.truth"),
    ],
)
def test_a_deliberate_breach_is_found(tmp_path, relative, text, expected):
    assert violations(make_tree(tmp_path, {relative: text})) == [expected]


def test_the_modules_that_may_use_the_truth_and_the_one_operator_client_are_not_flagged(tmp_path):
    allowed = {
        "truth/store.py": "import sqlite3  # truth.db\n",
        "shop/operator.py": "from rca.truth.store import TruthStore\n",
        "shop/app.py": "from rca.truth.store import TruthStore\n",
        "harness/scoring.py": "from rca.truth.store import TruthStore\n",
        "console/operator_client.py": "PATH = '/operator/inject'\n",
        "inject.py": "URL = '/operator/reset'\n",
    }
    assert violations(make_tree(tmp_path, allowed)) == []


@pytest.fixture
def after_every_incident(world, operator):
    """The published side after every incident of the checklist has been injected once."""
    for incident in operator.incidents():
        operator.inject(incident["id"])
        world.clock.advance(3 * 3600)
        operator.tick()
        operator.reset()
        world.clock.advance(INJECTION_SETTLE_MINUTES * 60)  # the operator refuses a new fault while the last alert settles
    return world


def test_published_tables_are_only_the_published_ones(after_every_incident, world):
    # sqlite_* tables are SQLite's own bookkeeping (e.g. sqlite_sequence), not something the shop publishes
    names = {
        r[0]
        for r in sqlite3.connect(world.telemetry.path).execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite\\_%' ESCAPE '\\'"
        )
    }
    published = {"change_log", "config_versions", "data_quirks", "text_artifacts"}  # step 2
    metrics = {  # step 3: counts and samples of what shoppers did, never anything about why
        "minute_agg",
        "lat_hist",
        "item_hour",
        "availability_hourly",
        "price_history",
        "checkout_observations",  # step 5: count-only checkout dimensions, never session ids or payment details
        "logs_sample",
        "ingest_status",
        "meta",
    }
    assert names == published | metrics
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
