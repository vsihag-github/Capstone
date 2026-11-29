"""The submitted system's trace, its frozen-code guard and its paired comparison (offline)."""

import json
import subprocess

import pytest
from tools import paired_compare_submitted as paired

from rca.agent.store import InvestigationStore
from rca.harness import guards
from rca.harness.systems import submitted


def _store(tmp_path):
    store = InvestigationStore(tmp_path / "investigator.db")
    assert store.start("INV-1", "item-1") and store.claim("INV-1")
    return store


def test_trace_carries_what_the_taxonomy_reads_and_flags_a_rejected_ranking(tmp_path):
    store = _store(tmp_path)
    store.event("INV-1", "tool_called", {"tool": "funnel_compare", "signals": ["a"]})
    store.event("INV-1", "evidence_labelled", {"signal": "a", "label": "supports", "evidence_ids": ["INV-1:E1"]})
    store.event("INV-1", "retest_result", {"status": "confirmed", "reason": "fresh"})
    store.event("INV-1", "historical_hints_result", {"status": "ok", "documents": [{"id": "old-1"}]})
    store.event("INV-1", "ranking_proposed", {"revision": 1, "proposal": {"candidates": [{"cause": "inventory"}]},
                                                 "validation_errors": ["unsupported citation for inventory: x"]})
    store.request_human_review("INV-1", "model ranking failed validation after one revision")
    out = submitted.to_output(store, "INV-1", "hypothesis")
    trace = out["trace"]
    assert out["outcome"] == "inconclusive" and trace["model_failure"] is True and trace["invalid_output"] is True
    assert trace["tools_called"] == ["funnel_compare"] and trace["retrieved"] == ["old-1"]
    assert trace["labeler"] == [{"evidence_id": "INV-1:E1", "label": "supports"}]


def test_a_chosen_abstention_is_not_a_model_failure(tmp_path):
    store = _store(tmp_path)
    store.event("INV-1", "retest_result", {"status": "recovered", "reason": "no drop"})
    out = submitted.to_output(store, "INV-1", "hypothesis")
    assert out["outcome"] == "no_confirmed_drop" and out["trace"]["model_failure"] is False


def test_submitted_needs_the_corpus_and_cannot_run_on_the_first_held_out_set():
    assert submitted.run_item.needs_corpus is True
    assert "submitted" in guards.SPENT[guards.FREEZE_TAG]


def _repo(tmp_path):
    def git(*args):
        return subprocess.run(["git", *args], cwd=tmp_path, capture_output=True, text=True, check=True).stdout.strip()
    git("init", "-q")
    git("config", "user.email", "a@b.c")
    git("config", "user.name", "t")
    for folder in ("src", "spec", "corpus"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "f.txt").write_text("1")
    git("add", "-A")
    git("commit", "-qm", "x")
    return git


def test_frozen_code_is_rechecked_by_the_guard(tmp_path):
    git = _repo(tmp_path)
    config = tmp_path / "cfg.json"
    config.write_text(json.dumps({"src_tree": git("rev-parse", "HEAD:src")}))
    guards.check_code(config, tmp_path)  # same tree, clean
    (tmp_path / "src" / "f.txt").write_text("2")
    with pytest.raises(guards.HeldOutRefused, match="uncommitted"):
        guards.check_code(config, tmp_path)
    git("commit", "-qam", "change")
    with pytest.raises(guards.HeldOutRefused, match="not the tree"):
        guards.check_code(config, tmp_path)
    config.write_text(json.dumps({}))  # other systems carry no src_tree: not checked
    guards.check_code(config, tmp_path)


def _run(folder, rows, sha, items=None):
    folder.mkdir()
    (folder / "scored.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (folder / "metrics.json").write_text(json.dumps({"policy": {"policy_sha256": sha}}))  # as the harness writes it
    if items is not None:
        (folder / "items.jsonl").write_text("".join(json.dumps(r) + "\n" for r in items))
    return folder / "scored.jsonl"


def test_paired_comparison_refuses_different_policies_and_reports_the_strict_row(tmp_path, capsys):
    ids = [f"GB-{i:02d}" for i in range(12)]
    ours = [{"item_id": i, "passed": n < 8, "abstained_correctly": None, "high_conf_wrong": False} for n, i in enumerate(ids)]
    rules = [{"item_id": i, "passed": True, "abstained_correctly": None, "high_conf_wrong": False} for i in ids]
    items = [{"item_id": i, "trace": {"model_failure": n < 3}} for n, i in enumerate(ids)]
    a = _run(tmp_path / "a", ours, "aa", items)
    b = _run(tmp_path / "b", rules, "bb")
    assert paired.main(["--submitted", str(a), "--rules", str(b), "--out", str(tmp_path / "o.json")]) == 2
    c = _run(tmp_path / "c", rules, "aa")
    assert paired.main(["--submitted", str(a), "--rules", str(c), "--out", str(tmp_path / "o.json")]) == 0
    report = json.loads((tmp_path / "o.json").read_text())
    assert report["comparisons"]["passed_model_failure_as_fail"]["n_model_failure_items"] == 3
    assert report["primary_decision"] in ("supported", "not supported", "rules better")
