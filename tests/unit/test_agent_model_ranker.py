"""Ranking comes from model JSON; failures hand off rather than producing code order."""

import asyncio
import json

import pytest
from tests.doubles.fake_llm import FakeLLM

from rca.agent.model_ranker import propose_ranking
from rca.agent.ranking import SignalFinding
from rca.agent.store import InvestigationStore
from rca.core.config import Settings
from rca.core.spec import get_spec
from rca.llm.client import ModelClient
from rca.llm.gateway import CallLog, Gateway


def model(fake, path):
    settings = Settings(llm_api_key="test-key", llm_base_url="https://example.invalid/v1")
    return Gateway(
        settings, client=ModelClient(settings, transport=fake.transport()),
        log=CallLog(path), sleep=lambda _: asyncio.sleep(0),
    )


@pytest.mark.asyncio
async def test_model_order_is_preserved_and_call_visible(tmp_path):
    spec = get_spec()
    cause = "inventory"
    sid = "inventory.cart_per_click_drop"
    investigation_id = "INV-test"
    eid = f"{investigation_id}:E1"
    reply = {
        "abstain": False, "uncertainty": "Inventory missing",
        "candidates": [{"cause": cause, "confidence": "medium", "supports": [sid],
                        "contradicts": [], "rationale": "Cart rate fell"}],
    }
    db = tmp_path / "investigator.db"
    store = InvestigationStore(db)
    assert store.start(investigation_id, "incident-test") and store.claim(investigation_id)
    result = await propose_ranking(
        investigation_id, {sid: SignalFinding(signal=sid, label="supports", evidence_ids=(eid,))},
        {eid}, "confirmed", spec, model(FakeLLM(json.dumps(reply)), db), store,
    )
    assert result.accepted and [candidate.cause for candidate in result.proposal.candidates] == [cause]
    assert store.get(investigation_id)["model_calls"] == 1
    assert "ranking_validated" in [event["type"] for event in store.events_after(0, investigation_id)]


@pytest.mark.asyncio
async def test_invalid_ranking_hands_off_after_one_revision(tmp_path):
    db = tmp_path / "investigator.db"
    store = InvestigationStore(db)
    assert store.start("INV-fail", "incident-fail") and store.claim("INV-fail")
    reply = json.dumps({"abstain": False, "candidates": [{"cause": "imaginary", "confidence": "high",
                                                           "rationale": "made up"}]})
    result = await propose_ranking(
        "INV-fail", {}, set(), "confirmed", get_spec(), model(FakeLLM(reply, reply), db), store,
    )
    assert not result.accepted and store.get("INV-fail")["state"] == "awaiting_human_review"
    assert store.get("INV-fail")["model_calls"] == 2
    assert "unknown cause: imaginary" in result.errors
    assert [event["type"] for event in store.events_after(0, "INV-fail")].count("ranking_proposed") == 2


@pytest.mark.asyncio
async def test_unconfigured_model_requests_human_not_code_ranking(tmp_path):
    db = tmp_path / "investigator.db"
    store = InvestigationStore(db)
    assert store.start("INV-off", "incident-off") and store.claim("INV-off")
    result = await propose_ranking(
        "INV-off", {}, set(), "confirmed", get_spec(), Gateway(Settings()), store,
    )
    assert not result.accepted and result.proposal is None and result.model_calls == 0
    assert store.get("INV-off")["state"] == "awaiting_human_review"
    assert store.get("INV-off")["outcome"] is None
