"""A reviewed pre-network failure retries once, only after configuration, from persisted evidence."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

from tests.doubles.fake_llm import FakeLLM

from rca.agent import queue, runner
from rca.agent.retest import Retest
from rca.agent.store import InvestigationStore
from rca.core.config import Settings
from rca.llm.client import ModelClient
from rca.llm.gateway import CallLog, Gateway
from tools_fixture import build, context

CORPUS = Path(__file__).resolve().parents[2] / "corpus"


def _awaiting_config(monkeypatch, tmp_path):
    folder = build(tmp_path)
    ctx = context(folder)
    store = InvestigationStore(folder / "investigator.db")
    monkeypatch.setattr(runner, "retest", lambda _: Retest("confirmed", "all", None, None, reason="fresh"))
    runner.collect("INV-1", "incident-1", ctx, store, CORPUS, without_rag=True, defer_ranking=True)
    asyncio.run(runner.rank_collected("INV-1", ctx.spec, store, Gateway(Settings())))
    assert store.get("INV-1")["state"] == "awaiting_human_review"
    before = store.events_after(0, "INV-1")[-1]["seq"]
    assert store.respond_to_review("INV-1", "Neha", "model configured locally", "note", before)
    assert store.get("INV-1")["state"] == "awaiting_model_configuration"
    return ctx, store


def test_reviewer_response_waits_for_config_then_uses_real_model_gateway(monkeypatch, tmp_path):
    ctx, store = _awaiting_config(monkeypatch, tmp_path)
    settings = Settings(llm_api_key="test-key", llm_base_url="https://example.invalid/v1")
    response = json.dumps({"abstain": True, "candidates": [], "uncertainty": "insufficient evidence"})
    fake = FakeLLM(response)
    gateway = Gateway(settings, client=ModelClient(settings, transport=fake.transport()),
                      log=CallLog(store.path), sleep=lambda _: asyncio.sleep(0))
    try:
        service = SimpleNamespace(spec=ctx.spec)
        monkeypatch.setattr(queue, "get_settings", lambda: Settings())
        assert queue.retry_pending_ranking(service, store, gateway) is None
        assert store.get("INV-1")["state"] == "awaiting_model_configuration"
        monkeypatch.setattr(queue, "get_settings", lambda: settings)
        assert queue.retry_pending_ranking(service, store, gateway) == "INV-1"
        row = store.get("INV-1")
        assert row["state"] == "awaiting_human_review" and row["model_calls"] == 1
        assert len(fake.requests) == 1
        assert all("model configured locally" not in str(request) for request in fake.requests)
        assert any(event["type"] == "ranking_proposed" for event in store.events_after(0, "INV-1"))
        assert queue.retry_pending_ranking(service, store, gateway) is None  # only one retry
    finally:
        ctx.telemetry.close()


def test_retry_requires_review_and_stale_form_is_rejected(monkeypatch, tmp_path):
    ctx, store = _awaiting_config(monkeypatch, tmp_path)
    try:
        assert not store.request_model_retry("INV-1", 0)
        assert store.get("INV-1")["state"] == "awaiting_model_configuration"
    finally:
        ctx.telemetry.close()
