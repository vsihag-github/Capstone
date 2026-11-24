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
from rca.tools.base import Evidence, Status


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
    fake = FakeLLM(json.dumps(reply))
    evidence = Evidence(
        tool="funnel_compare", args={}, as_of="2026-01-01T00:00:00", status=Status.OK,
        summary="Cart conversion dropped 25%", numbers={"cart_per_click_change_pct": 25.0},
    )
    result = await propose_ranking(
        investigation_id, {sid: SignalFinding(signal=sid, label="supports", evidence_ids=(eid,))},
        {eid}, "confirmed", spec, model(fake, db), store, evidence={eid: evidence},
    )
    assert result.accepted and [candidate.cause for candidate in result.proposal.candidates] == [cause]
    assert store.get(investigation_id)["state"] == "running"
    packet = fake.requests[0]["messages"][1]["content"]
    assert "Cart conversion dropped 25%" in packet and "critical" in packet
    assert store.get(investigation_id)["model_calls"] == 1
    events = store.events_after(0, investigation_id)
    assert "ranking_validated" in [event["type"] for event in events]
    exchanges = [json.loads(event["payload"]) for event in events if event["type"] == "model_http_exchange"]
    assert len(exchanges) == 1
    assert exchanges[0]["base_url"] == "https://example.invalid/v1"
    assert "Cart conversion dropped 25%" in exchanges[0]["request"]
    assert '"abstain"' in exchanges[0]["response"]


@pytest.mark.asyncio
async def test_model_cannot_rank_with_missing_evidence_packet(tmp_path):
    db = tmp_path / "investigator.db"
    store = InvestigationStore(db)
    assert store.start("INV-missing", "incident-missing") and store.claim("INV-missing")
    with pytest.raises(ValueError, match="every cited investigation evidence"):
        await propose_ranking(
            "INV-missing", {}, {"INV-missing:E1"}, "confirmed", get_spec(), model(FakeLLM(), db), store,
        )
    assert store.get("INV-missing")["model_calls"] == 0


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
