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
from tools_fixture import FAULT_START, build, context

CORPUS = Path(__file__).resolve().parents[2] / "corpus"


def _confirmed(monkeypatch):
    monkeypatch.setattr(runner, "retest", lambda ctx: Retest("confirmed", "whole", None, None, reason="fresh"))


def _run(folder, ctx, store, gateway):
    runner.collect("INV-1", "incident-1", ctx, store, CORPUS, without_rag=True, defer_ranking=True)
    assert store.get("INV-1")["state"] == "running"
    asyncio.run(runner.rank_collected("INV-1", ctx.spec, store, gateway))
    return store.get("INV-1"), [event["type"] for event in store.events_after(0, "INV-1")]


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
