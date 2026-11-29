"""A retry that validates after an earlier attempt was filtered must still publish its own ranking."""

import asyncio
import json
from pathlib import Path

from tests.doubles.fake_llm import FakeLLM

from rca.agent import runner
from rca.agent.retest import Retest
from rca.agent.store import InvestigationStore
from rca.core.config import Settings
from rca.llm.client import ModelClient
from rca.llm.gateway import CallLog, Gateway
from rca.tools.base import Evidence, Status
from tools_fixture import build, context

CORPUS = Path(__file__).resolve().parents[2] / "corpus"


def test_clean_retry_after_a_filtered_first_attempt_publishes(monkeypatch, tmp_path):
    folder = build(tmp_path)
    ctx = context(folder)
    store = InvestigationStore(folder / "investigator.db")
    monkeypatch.setattr(runner, "retest", lambda c: Retest("confirmed", "whole", None, None, reason="fresh"))
    monkeypatch.setattr(runner, "call_tool", lambda name, args, c: Evidence(
        tool=name, args=args, as_of=c.as_of.isoformat(), status=Status.OK, summary="none", data={"documents": []}))
    sid = "price.change_in_log"

    def candidate(cause, supports, rationale, confidence="low"):
        return {"cause": cause, "confidence": confidence, "supports": supports, "contradicts": [], "rationale": rationale}

    # the first attempt has an uncited candidate (filtered) and claims high confidence on one support (the gate rejects it)
    first = {"abstain": False, "candidates": [
        candidate("price_promo", [sid], "price change", "high"), candidate("inventory", [], "rule out")]}
    second = {"abstain": False, "candidates": [candidate("price_promo", [sid], "price change")]}
    fake = FakeLLM(json.dumps(first), json.dumps(second))
    settings = Settings(llm_api_key="test-key", llm_base_url="https://example.invalid/v1")
    gateway = Gateway(settings, client=ModelClient(settings, transport=fake.transport()),
                      log=CallLog(store.path), sleep=lambda _: asyncio.sleep(0))
    assert store.start("INV-1", "incident-1") and store.claim("INV-1")
    store.event("INV-1", "retest_result", {"status": "confirmed", "reason": "fresh final data"})
    evidence_id = store.add_evidence("INV-1", Evidence(
        tool="change_log", args={}, as_of=ctx.as_of.isoformat(), status=Status.OK, summary="price change"))
    store.event("INV-1", "evidence_labelled", {"signal": sid, "label": "supports",
                "evidence_ids": [evidence_id], "aligned": False, "reason": ""})
    asyncio.run(runner.rank_collected("INV-1", ctx.spec, store, gateway, context=ctx))
    events = [e["type"] for e in store.events_after(0, "INV-1")]
    assert events.count("ranking_proposed") == 2 and events.count("ranking_filtered") == 1  # the first attempt only
    assert store.get("INV-1")["state"] == "report_ready"
    report = json.loads(store.get("INV-1")["report"])
    assert [h["cause"] for h in report["ranked_hypotheses"]] == ["price_promo"]
