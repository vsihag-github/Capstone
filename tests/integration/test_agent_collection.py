"""Collect evidence through actual read-only tools without inventing a verdict."""

import json
from datetime import UTC, timedelta
from pathlib import Path

from rca.agent.runner import collect
from rca.agent.store import InvestigationStore
from rca.core.clock import FakeClock
from rca.tools import Evidence, Status
from tools_fixture import FAULT_START, build, context

CORPUS = Path(__file__).resolve().parents[2] / "corpus"


def test_collection_persists_tool_evidence_but_never_claims_a_cause(tmp_path):
    folder = build(tmp_path)
    ctx = context(folder)
    store = InvestigationStore(folder / "investigator.db")
    try:
        result = collect("investigation-1", "incident-1", ctx, store, CORPUS, without_rag=True)
        assert result.incomplete
        assert "re-test" in result.reason
        row = store.get("investigation-1")
        assert row["report"] is None and row["outcome"] is None
        assert row["tool_calls"] == len(result.evidence_ids) <= 20
        assert json.loads(row["checkpoint"])["steps"] == ["checks", "labels"]
        labelled = [event for event in store.events_after(0, "investigation-1") if event["type"] == "evidence_labelled"]
        assert len(labelled) == len(ctx.spec.causes.all_signals())
        events = store.events_after(0, "investigation-1")
        assert sum(event["type"] == "tool_result" for event in events) == row["tool_calls"]
        assert any(event["type"] == "retest_result" for event in events)
        assert events[-1]["type"] == "incomplete"
        assert row["state"] == "incomplete"
    finally:
        ctx.telemetry.close()


def test_partial_resume_rejects_changed_snapshot_without_relabelling(tmp_path):
    folder = build(tmp_path)
    early = context(folder, as_of=FAULT_START + timedelta(minutes=20))
    store = InvestigationStore(folder / "investigator.db")
    try:
        assert store.start("INV-partial", "incident-partial") and store.claim("INV-partial")
        from rca.agent.checklist import plan
        check = plan(early, CORPUS, without_rag=True)[0]
        evidence_id = store.add_evidence(
            "INV-partial",
            Evidence(tool=check.tool, args=check.args, as_of=early.as_of.isoformat(), status=Status.OK, summary="old"),
        )
        assert store.interrupt_running() == ["INV-partial"]
        later = context(folder, as_of=FAULT_START + timedelta(minutes=30))
        try:
            result = collect("INV-partial", "incident-partial", later, store, CORPUS, without_rag=True)
        finally:
            later.telemetry.close()
        assert result.incomplete and result.evidence_ids == (evidence_id,)
        assert "cannot be safely resumed" in result.reason
        assert store.get("INV-partial")["state"] == "incomplete"
        assert "evidence_labelled" not in [event["type"] for event in store.events_after(0, "INV-partial")]
    finally:
        early.telemetry.close()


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
        assert store.get("INV-wait")["state"] == "incomplete"
        events = [event["type"] for event in store.events_after(0, "INV-wait")]
        assert events.count("tool_result") == count
        assert events.count("evidence_labelled") == len(early.spec.causes.all_signals())
        assert "waiting_for_retest" in events and events.count("retest_result") == 2
    finally:
        early.telemetry.close()
