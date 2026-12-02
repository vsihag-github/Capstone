"""Confirmed fresh-data checks hand off to model or human without inventing a report."""

import asyncio
import json
from pathlib import Path

from tests.doubles.fake_llm import FakeLLM

from rca.agent import runner
from rca.agent.retest import Retest
from rca.agent.store import InvestigationStore
from rca.core.clock import FakeClock
from rca.core.config import Settings
from rca.llm.client import ModelClient
from rca.llm.gateway import CallLog, Gateway
from rca.tools.base import Evidence, Status
from tools_fixture import FAULT_START, build, context

CORPUS = Path(__file__).resolve().parents[2] / "corpus"


def _confirmed(monkeypatch):
    monkeypatch.setattr(runner, "retest", lambda ctx: Retest("confirmed", "whole", None, None, reason="fresh"))


def _run(folder, ctx, store, gateway):
    runner.collect("INV-1", "incident-1", ctx, store, CORPUS, without_rag=True, defer_ranking=True)
    assert store.get("INV-1")["state"] == "running"
    asyncio.run(runner.rank_collected("INV-1", ctx.spec, store, gateway))
    return store.get("INV-1"), [event["type"] for event in store.events_after(0, "INV-1")]


def test_valid_ranking_runs_dated_rag_once_without_claiming_diagnosis(monkeypatch, tmp_path):
    folder = build(tmp_path)
    ctx = context(folder)
    store = InvestigationStore(folder / "investigator.db")
    _confirmed(monkeypatch)
    sid = "price.change_in_log"
    fake = FakeLLM(json.dumps({"abstain": False, "candidates": [{
        "cause": "price_promo", "confidence": "low", "supports": [sid],
        "contradicts": [], "rationale": "A price change was logged"}]}))
    settings = Settings(llm_api_key="test-key", llm_base_url="https://example.invalid/v1")
    gateway = Gateway(settings, client=ModelClient(settings, transport=fake.transport()),
                      log=CallLog(store.path), sleep=lambda _: asyncio.sleep(0))
    requests = []

    def search(name, args, context):
        requests.append((name, args, context.incident.onset))
        return Evidence(tool=name, args=args, as_of=context.as_of.isoformat(), status=Status.OK,
                        summary="historical hint", data={"version": "test-v1", "documents": [
                            {"id": "old-case", "date": "2025-01-01", "type": "incident", "text": "prior outage"}]})

    try:
        assert store.start("INV-1", "incident-1") and store.claim("INV-1")
        store.event("INV-1", "retest_result", {"status": "confirmed", "reason": "fresh final data"})
        evidence_id = store.add_evidence("INV-1", Evidence(
            tool="change_log", args={}, as_of=ctx.as_of.isoformat(), status=Status.OK, summary="price change"
        ))
        store.event("INV-1", "evidence_labelled", {"signal": sid, "label": "supports",
                    "evidence_ids": [evidence_id], "aligned": False, "reason": ""})
        monkeypatch.setattr(runner, "call_tool", search)
        asyncio.run(runner.rank_collected("INV-1", ctx.spec, store, gateway, context=ctx))
        events = [(e["type"], json.loads(e["payload"])) for e in store.events_after(0, "INV-1")]
        assert [name for name, _ in events].count("historical_hints_result") == 1
        hints = next(payload for name, payload in events if name == "historical_hints_result")
        assert hints["documents"][0]["historical_hint_only"] is True
        assert all(r[0] == "search_docs" and r[1]["document_type"] == "incident" for r in requests)
        assert len(requests) >= 1  # hybrid: baseline queries from ranked causes + broad stage query
        report = json.loads(store.get("INV-1")["report"])
        assert store.get("INV-1")["state"] == "report_ready"
        assert report["outcome"] == "inconclusive" and report["validated"] is False
        assert report["ranked_hypotheses"][0]["supports"][0]["evidence_ids"] == [evidence_id]
        assert report["historical_hints"]["document_ids"] == ["old-case"]
        assert "report_ready" in [name for name, _ in events]
        assert [name for name, _ in events].index("ranking_validated") < [name for name, _ in events].index(
            "historical_hints_result"
        ) < [name for name, _ in events].index("report_ready")
        from rca.remediation.plan import propose
        assert propose(report, ctx.spec, fingerprint={}, verified_active={}, targets={}) is None
    finally:
        ctx.telemetry.close()


def test_interrupted_after_validation_resumes_rag_without_repeating_model(monkeypatch, tmp_path):
    folder = build(tmp_path)
    ctx = context(folder)
    store = InvestigationStore(folder / "investigator.db")
    sid = "price.change_in_log"
    calls = []

    def search(name, args, context):
        calls.append(name)
        return Evidence(tool=name, args=args, as_of=context.as_of.isoformat(), status=Status.NO_DATA,
                        summary="no dated references", reason="no dated references")

    try:
        assert store.start("INV-1", "incident-1") and store.claim("INV-1")
        store.event("INV-1", "retest_result", {"status": "confirmed"})
        evidence_id = store.add_evidence("INV-1", Evidence(
            tool="change_log", args={}, as_of=ctx.as_of.isoformat(), status=Status.OK, summary="price change"
        ))
        store.event("INV-1", "evidence_labelled", {"signal": sid, "label": "supports",
                    "evidence_ids": [evidence_id], "aligned": False, "reason": ""})
        proposal = {"abstain": False, "candidates": [{"cause": "price_promo", "confidence": "low",
                    "supports": [sid], "contradicts": [], "rationale": "Logged change"}]}
        store.event("INV-1", "ranking_proposed", {"revision": 0, "proposal": proposal, "validation_errors": []})
        store.event("INV-1", "ranking_validated", {"order": ["price_promo"]})
        assert store.interrupt_running() == ["INV-1"] and store.claim("INV-1")
        monkeypatch.setattr(runner, "call_tool", search)
        asyncio.run(runner.rank_collected("INV-1", ctx.spec, store, Gateway(Settings()), context=ctx))
        assert store.get("INV-1")["state"] == "report_ready"
        assert json.loads(store.get("INV-1")["report"])["historical_hints"]["status"] == "no_data"
        assert all(c == "search_docs" for c in calls) and len(calls) >= 1
        assert not any(e["type"] == "model_call_started" for e in store.events_after(0, "INV-1"))
    finally:
        ctx.telemetry.close()


def test_retrieval_failure_stays_visible_and_never_confirms_a_cause(monkeypatch, tmp_path):
    folder = build(tmp_path)
    ctx = context(folder)
    store = InvestigationStore(folder / "investigator.db")
    sid = "price.change_in_log"
    settings = Settings(llm_api_key="test-key", llm_base_url="https://example.invalid/v1")
    reply = json.dumps({"abstain": False, "candidates": [{"cause": "price_promo", "confidence": "low",
        "supports": [sid], "contradicts": [], "rationale": "Logged price change"}]})
    fake = FakeLLM(reply)
    gateway = Gateway(settings, client=ModelClient(settings, transport=fake.transport()),
                      log=CallLog(store.path), sleep=lambda _: asyncio.sleep(0))
    seen = []

    def unavailable(name, args, context):
        seen.append(name)
        return Evidence(tool=name, args=args, as_of=context.as_of.isoformat(), status=Status.ERROR,
                        reason="index missing", summary="index missing")

    try:
        assert store.start("INV-1", "incident-1") and store.claim("INV-1")
        store.event("INV-1", "retest_result", {"status": "confirmed", "reason": "final data"})
        evidence_id = store.add_evidence("INV-1", Evidence(
            tool="change_log", args={}, as_of=ctx.as_of.isoformat(), status=Status.OK, summary="price change"
        ))
        store.event("INV-1", "evidence_labelled", {"signal": sid, "label": "supports",
                    "evidence_ids": [evidence_id], "aligned": False, "reason": ""})
        monkeypatch.setattr(runner, "call_tool", unavailable)
        asyncio.run(runner.rank_collected("INV-1", ctx.spec, store, gateway, context=ctx))
        report = json.loads(store.get("INV-1")["report"])
        assert report["outcome"] == "inconclusive" and report["validated"] is False
        assert report["historical_hints"] == {"status": "error", "document_ids": []}
        assert all(s == "search_docs" for s in seen) and len(seen) >= 1
        assert store.get("INV-1")["tool_calls"] >= 1  # RAG hints are not current incident evidence
    finally:
        ctx.telemetry.close()


def test_confirmed_retest_with_no_model_requests_review(monkeypatch, tmp_path):
    folder = build(tmp_path)
    ctx = context(folder)
    store = InvestigationStore(folder / "investigator.db")
    _confirmed(monkeypatch)
    try:
        row, events = _run(folder, ctx, store, Gateway(Settings()))
        assert row["state"] == "awaiting_human_review" and row["model_calls"] == 0
        assert row["outcome"] is None and row["report"] is None
        assert events.index("retest_result") < events.index("model_call_started") < events.index("review_requested")
        assert len(store.reviews_pending()) == 1
    finally:
        ctx.telemetry.close()


def test_invalid_model_ranking_requests_review_after_revision(monkeypatch, tmp_path):
    folder = build(tmp_path)
    ctx = context(folder)
    store = InvestigationStore(folder / "investigator.db")
    _confirmed(monkeypatch)
    settings = Settings(llm_api_key="test-key", llm_base_url="https://example.invalid/v1")
    reply = json.dumps({"abstain": False, "candidates": [{"cause": "imaginary", "confidence": "high",
                                                           "rationale": "made up"}]})
    fake = FakeLLM(reply, reply)
    gateway = Gateway(settings, client=ModelClient(settings, transport=fake.transport()),
                      log=CallLog(store.path), sleep=lambda _: asyncio.sleep(0))
    try:
        row, events = _run(folder, ctx, store, gateway)
        assert row["state"] == "awaiting_human_review" and row["model_calls"] == 2
        assert events.count("ranking_proposed") == 2 and "review_requested" in events
        assert row["outcome"] is None and row["report"] is None
    finally:
        ctx.telemetry.close()


def test_interrupted_ranking_does_not_repeat_checklist_or_model_attempt(monkeypatch, tmp_path):
    from datetime import UTC, timedelta

    folder = build(tmp_path)
    ctx = context(folder)
    clock = FakeClock((FAULT_START + timedelta(minutes=20)).replace(tzinfo=UTC))
    store = InvestigationStore(folder / "investigator.db", clock)
    _confirmed(monkeypatch)
    try:
        runner.collect("INV-1", "incident-1", ctx, store, CORPUS, without_rag=True, defer_ranking=True)
        count = store.get("INV-1")["tool_calls"]
        store.event("INV-1", "model_call_started", {"purpose": "rank_causes"})
        assert store.interrupt_running() == ["INV-1"]
        assert store.claim("INV-1")
        asyncio.run(runner.rank_collected("INV-1", ctx.spec, store, Gateway(Settings())))
        assert store.get("INV-1")["state"] == "awaiting_human_review"
        assert store.get("INV-1")["tool_calls"] == count
        assert len(store.reviews_pending()) == 1
        assert not any(event["type"] == "model_call_finished" for event in store.events_after(0, "INV-1"))
    finally:
        ctx.telemetry.close()


def test_unfit_ranking_packet_hands_off_without_retry(monkeypatch, tmp_path):
    folder = build(tmp_path)
    ctx = context(folder)
    store = InvestigationStore(folder / "investigator.db")
    _confirmed(monkeypatch)
    monkeypatch.setattr("rca.agent.model_ranker.fit_prompt", lambda parts: ("", True))
    try:
        row, events = _run(folder, ctx, store, Gateway(Settings()))
        assert row["state"] == "awaiting_human_review" and row["model_calls"] == 0
        assert "review_requested" in events and "model_call_started" not in events
        assert row["report"] is None
    finally:
        ctx.telemetry.close()


def test_retest_not_confirmed_never_reaches_ranker(monkeypatch, tmp_path):
    folder = build(tmp_path)
    ctx = context(folder)
    store = InvestigationStore(folder / "investigator.db")
    monkeypatch.setattr(runner, "retest", lambda ctx: Retest("recovered", "whole", None, None, reason="healthy"))
    try:
        runner.collect("INV-1", "incident-1", ctx, store, CORPUS, without_rag=True, defer_ranking=True)
        row = store.get("INV-1")
        assert row["state"] == "incomplete" and row["model_calls"] == 0
        assert not any(event["type"] == "ranking_ready" for event in store.events_after(0, "INV-1"))
    finally:
        ctx.telemetry.close()
