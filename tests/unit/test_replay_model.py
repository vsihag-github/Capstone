"""Offline replay cannot use sealed truth in the request; validates and scores only after the reply."""

import asyncio
import importlib.util
import json
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from rca.agent.ranking import SignalFinding
from rca.core.spec import load_spec
from rca.llm.client import Reply
from rca.tools import Evidence

SCRIPT = Path(__file__).resolve().parents[2] / "tools/replay_model.py"
spec = importlib.util.spec_from_file_location("replay_model", SCRIPT)
replay_model = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay_model)


class FakeClient:
    def __init__(self, response):
        self.response = response
        self.settings = SimpleNamespace(llm_model="test-model")
        self.prompts = []

    def payload(self, system, prompt, purpose, investigation_id, attempt, *, structured):
        self.prompts.append(prompt)
        return {"system": system, "user": prompt}

    async def complete(self, payload, timeout):
        return Reply(json.dumps(self.response), "stop", 20, 30)


def test_snapshot_reads_saved_records_without_truth(tmp_path):
    path = tmp_path / "investigator.db"
    with sqlite3.connect(path) as db:
        db.executescript("""CREATE TABLE investigations(id TEXT); CREATE TABLE evidence(id TEXT,investigation_id TEXT,
        sequence INTEGER,record TEXT); CREATE TABLE investigation_events(seq INTEGER,scope TEXT,scope_id TEXT,
        type TEXT,payload TEXT);""")
        db.execute("INSERT INTO investigations VALUES ('INV-1')")
        record = Evidence.model_validate({"tool": "search", "args": {}, "as_of": "2026-01-08T12:00:00",
                                          "status": "ok", "summary": "sample"})
        db.execute("INSERT INTO evidence VALUES (?,?,?,?)", ("INV-1:E1", "INV-1", 1, record.model_dump_json()))
        finding = SignalFinding(signal="ranking.change_in_log", label="supports", evidence_ids=("INV-1:E1",))
        db.execute("INSERT INTO investigation_events VALUES (1,'investigation','INV-1','evidence_labelled',?)",
                   (finding.model_dump_json(),))
        db.execute("INSERT INTO investigation_events VALUES (2,'investigation','INV-1','retest_result',?)",
                   (json.dumps({"status": "confirmed"}),))
    result = replay_model.snapshot(path, "INV-1")
    assert result["evidence_ids"] == ["INV-1:E1"]
    assert result["packet"]["retest"] == "confirmed"
    assert "truth" not in json.dumps(result).lower()
    with pytest.raises(FileExistsError):
        target = tmp_path / "snapshot.json"
        replay_model.save_private(target, result)
        replay_model.save_private(target, result)
    assert target.stat().st_mode & 0o777 == 0o600


def test_prepare_uses_new_default_name_without_overwriting(tmp_path, monkeypatch, capsys):
    db_path = tmp_path / "investigator.db"
    db_path.touch()
    monkeypatch.setattr(replay_model, "snapshot", lambda db, investigation_id: {"id": investigation_id})
    monkeypatch.chdir(tmp_path)
    argv = ["replay_model.py", "prepare", "INV-11", "--db", str(db_path)]
    monkeypatch.setattr(sys, "argv", argv)
    assert replay_model.main() == 0
    original = tmp_path / "data/replays/INV-11-snapshot.json"
    original_bytes = original.read_bytes()
    assert replay_model.main() == 0
    second = tmp_path / "data/replays/INV-11-snapshot-2.json"
    assert original.read_bytes() == original_bytes
    assert second.exists()
    assert second.stat().st_mode & 0o777 == 0o600
    assert "snapshot-2.json" in capsys.readouterr().out

    monkeypatch.setattr(sys, "argv", [*argv, "--out", str(original)])
    assert replay_model.main() == 1  # explicit destination still protects the existing file
    assert original.read_bytes() == original_bytes


def test_truth_id_is_selected_explicitly_and_placeholder_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="INV-11: TRUTH-0006"):
        replay_model.read_truth(tmp_path / "nonexistent.db", "TRUTH-XXXX")
    db_path = tmp_path / "truth.db"
    with sqlite3.connect(db_path) as db:
        db.execute("CREATE TABLE incidents (id TEXT,kind TEXT,causes TEXT)")
        db.execute("INSERT INTO incidents VALUES ('TRUTH-0006','single','[\"latency\"]')")
    assert replay_model.read_truth(db_path, "TRUTH-0006")["causes"] == ["latency"]
    with pytest.raises(ValueError, match="unknown truth ID"):
        replay_model.read_truth(db_path, "TRUTH-0011")


def test_model_abstention_is_scored_after_validation_without_truth_in_prompt():
    prepared = {"investigation_id": "INV-1", "prepared_at": "today", "prompt": "test packet",
                "system": "test system", "evidence_ids": ["INV-1:E1"], "findings": {}}
    truth = {"id": "TRUTH-0001", "kind": "single", "causes": [next(iter(load_spec().causes.cause))]}
    client = FakeClient({"abstain": True, "candidates": [], "uncertainty": "no evidence"})
    result = asyncio.run(replay_model.replay(prepared, truth, client=client))
    assert result["validated"]
    assert result["comparison"]["abstained"]
    assert not result["comparison"]["exact_set_match"]
    assert len(client.prompts) == 1
    assert truth["id"] not in client.prompts[0]
    assert truth["causes"][0] not in client.prompts[0]


def test_invalid_ranking_retains_raw_attempts_but_not_scored():
    prepared = {"investigation_id": "INV-1", "prepared_at": "today", "prompt": "test packet",
                "system": "test system", "evidence_ids": [], "findings": {}}
    truth = {"id": "TRUTH-0001", "kind": "single", "causes": ["inventory"]}
    client = FakeClient({"abstain": False, "candidates": [{"cause": "made-up", "confidence": "high",
                          "supports": [], "contradicts": [], "rationale": "guess"}]})
    result = asyncio.run(replay_model.replay(prepared, truth, client=client))
    assert not result["validated"]
    assert result["comparison"] is None
    assert len(result["attempts"]) == 2
    assert result["attempts"][0]["validation_errors"]
