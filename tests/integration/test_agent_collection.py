"""The live rule-based collector: real read-only tools, a re-test, and a checked report that never invents a cause."""

import json
from datetime import UTC, timedelta
from pathlib import Path

from rca.agent.runner import collect
from rca.agent.store import InvestigationStore
from rca.core.clock import FakeClock
from tools_fixture import FAULT_START, build, context

CORPUS = Path(__file__).resolve().parents[2] / "corpus"


def test_collection_persists_tool_evidence_and_abstains_when_the_evidence_cannot_name_a_cause(tmp_path):
    """The hand-made world has a click-stage drop and no change log, so nothing may be named: the report says so."""
    folder = build(tmp_path)
    ctx = context(folder)
    store = InvestigationStore(folder / "investigator.db")
    try:
        result = collect("investigation-1", "incident-1", ctx, store, CORPUS, without_rag=True)
        assert result.outcome is not None and result.outcome.startswith("Inconclusive")
        assert "re-test" in result.reason
        row = store.get("investigation-1")
        assert row["outcome"] == result.outcome and row["state"] == "completed"
        assert row["tool_calls"] == len(result.evidence_ids) <= 20
        assert json.loads(row["checkpoint"])["steps"] == ["checks"]
        report = store.report_for("investigation-1")
        assert report["outcome"] == "inconclusive" and report["causes"] == [] and report["validated"] is True
        assert report["abstain_reason"] == result.outcome and report["model_calls"] == 0
        assert "rule-based" in report["headline"] and "no language model" in report["headline"]
        events = store.events_after(0, "investigation-1")
        assert sum(event["type"] == "tool_result" for event in events) == row["tool_calls"]
        assert any(event["type"] == "retest_result" for event in events)
        assert events[-1]["type"] == "investigation_completed"
    finally:
        ctx.telemetry.close()


def test_wait_for_final_bucket_resumes_without_repeating_tools(tmp_path):
    folder = build(tmp_path)
    early = context(folder, as_of=FAULT_START + timedelta(minutes=9))
    clock = FakeClock((FAULT_START + timedelta(minutes=9)).replace(tzinfo=UTC))
    store = InvestigationStore(folder / "investigator.db", clock)
    try:
        result = collect("INV-wait", "incident-wait", early, store, CORPUS, without_rag=True)
        row = store.get("INV-wait")
        assert row["state"] == "awaiting_retest" and row["report"] is None
        assert store.next_pending()["id"] == "INV-wait"
        count = row["tool_calls"]
        clock.advance(11 * 60)
        with_result = context(folder, as_of=FAULT_START + timedelta(minutes=20))
        try:
            resumed = collect("INV-wait", "incident-wait", with_result, store, CORPUS, without_rag=True)
        finally:
            with_result.telemetry.close()
        assert resumed.evidence_ids == result.evidence_ids
        assert store.get("INV-wait")["tool_calls"] == count
        assert store.get("INV-wait")["state"] == "completed" and store.report_for("INV-wait") is not None
        events = [event["type"] for event in store.events_after(0, "INV-wait")]
        assert events.count("tool_result") == count
        assert "waiting_for_retest" in events and events.count("retest_result") == 2
    finally:
        early.telemetry.close()
