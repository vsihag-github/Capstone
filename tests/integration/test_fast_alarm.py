"""The offline fast-forward uses real final buckets and leaves the live shop alone."""

import importlib.util
import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest

from rca.detector.store import Store
from telemetry_fixture import Fault

SCRIPT = Path(__file__).resolve().parents[2] / "tools" / "fast_alarm.py"
SPEC = importlib.util.spec_from_file_location("fast_alarm", SCRIPT)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


def test_fast_forward_waits_for_finality_and_queues_once(tmp_path):
    result = module.run(tmp_path)
    assert result["synthetic_only"] is True
    assert result["elapsed_fake_minutes"] >= 10  # bucket end + session settling; no early-signal shortcut
    assert result["alarm_time"] == "2026-01-08T12:10:00"
    assert result["trigger_bucket"] == "2026-01-08T12:00:00"
    assert "all" in result["monitors"]
    assert result["investigations_queued"] == ["INV-1"]
    assert result["report"] == "not run; no cause inferred"
    with sqlite3.connect(tmp_path / "investigator.db") as db:
        assert db.execute("SELECT COUNT(*) FROM investigations").fetchone()[0] == 1
    assert all(alarm["bucket"] >= result["trigger_bucket"] for alarm in Store(tmp_path / "investigator.db").alarms(1))


def test_fault_free_data_never_becomes_an_alarm(tmp_path):
    with pytest.raises(RuntimeError, match="No alarm"):
        module.run(tmp_path, fault=None)
    assert Store(tmp_path / "investigator.db").incidents() == []


def test_fault_start_after_first_bucket_cannot_backdate_alarm(tmp_path):
    late = module.FAULT_AT + timedelta(minutes=5)
    result = module.run(tmp_path, fault=Fault(start=late, cart=0.5))
    assert result["trigger_bucket"] >= late.isoformat()
    assert result["elapsed_fake_minutes"] >= 15
