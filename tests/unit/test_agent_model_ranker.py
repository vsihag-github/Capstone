"""Ranking comes from model JSON; failures hand off rather than producing code order."""

import asyncio
import json

import pytest
from tests.doubles.fake_llm import FakeLLM

from rca.agent.model_ranker import SYSTEM, drop_uncited_candidates, propose_ranking, ranking_packet, repair_citations
from rca.agent.ranking import Ranking, SignalFinding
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
    assert fake.requests[0]["messages"][0]["content"] not in packet  # instructions are not repeated
    brief = json.loads(packet)
    inventory = next(item for item in brief["causes"] if item["cause"] == "inventory")
    signal = next(item for item in inventory["signals"] if item["id"] == sid)
    assert signal["label"] == "supports" and signal["evidence_ids"] == [eid]
    assert brief["retest_meaning"].endswith("NOT confirmed")
    assert eid in brief["evidence"]
    assert store.get(investigation_id)["model_calls"] == 1
    events = store.events_after(0, investigation_id)
    assert "ranking_validated" in [event["type"] for event in events]
    exchanges = [json.loads(event["payload"]) for event in events if event["type"] == "model_http_exchange"]
    assert len(exchanges) == 1
    assert exchanges[0]["base_url"] == "https://example.invalid/v1"
    assert "Cart conversion dropped 25%" in exchanges[0]["request"]
    assert '"abstain"' in exchanges[0]["response"]


def test_prompt_excludes_unsupported_candidates_without_weakening_validation():
    assert "exclude causes with zero supports" in SYSTEM
    assert "never cite neutral or unavailable" in SYSTEM


def test_packet_separates_unavailable_signals_and_omitted_evidence():
    spec = get_spec()
    evidence = {
        "INV-test:E1": Evidence(tool="latency_stats", args={}, as_of="2026-01-01", status=Status.OK,
                                summary="latency rose", numbers={"p95_ratio": 3.4}),
        "INV-test:E2": Evidence(tool="funnel_compare", args={}, as_of="2026-01-01", status=Status.OK,
                                provisional=True, summary="not final"),
    }
    finding = SignalFinding(signal="latency.percentiles_rise", label="unavailable",
                            evidence_ids=("INV-test:E1",), reason="missing_required_fields_or_timing")
    packet = ranking_packet({finding.signal: finding}, set(evidence), evidence, spec, "confirmed")
    latency = next(item for item in packet["causes"] if item["cause"] == "latency")
    signal = next(item for item in latency["signals"] if item["id"] == finding.signal)
    assert signal["label"] == "unavailable" and signal["reason"] == "missing_required_fields_or_timing"
    assert packet["omitted_evidence_ids"] == ["INV-test:E2"]
    assert "INV-test:E2" not in packet["evidence"]
    assert packet["evidence"]["INV-test:E1"]["numbers"]["p95_ratio"] == 3.4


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
async def test_uncited_candidate_is_filtered_but_raw_proposal_is_audited(tmp_path):
    db = tmp_path / "investigator.db"
    store = InvestigationStore(db)
    investigation_id = "INV-filter"
    assert store.start(investigation_id, "incident-filter") and store.claim(investigation_id)
    sid = "price.change_in_log"
    eid = f"{investigation_id}:E1"
    reply = json.dumps({"abstain": False, "candidates": [
        {"cause": "price_promo", "confidence": "low", "supports": [sid],
         "contradicts": [], "rationale": "A price change was logged"},
        {"cause": "inventory", "confidence": "low", "supports": [],
         "contradicts": [], "rationale": "Something to rule out"}], "uncertainty": "Cause uncertain"})
    fake = FakeLLM(reply)
    evidence = Evidence(tool="change_log", args={}, as_of="2026-01-01", status=Status.OK, summary="price change")
    result = await propose_ranking(
        investigation_id, {sid: SignalFinding(signal=sid, label="supports", evidence_ids=(eid,))},
        {eid}, "confirmed", get_spec(), model(fake, db), store, evidence={eid: evidence},
    )
    assert result.accepted and [c.cause for c in result.proposal.candidates] == ["price_promo"]
    assert store.get(investigation_id)["model_calls"] == 1
    events = store.events_after(0, investigation_id)
    raw = next(json.loads(e["payload"]) for e in events if e["type"] == "ranking_proposed")
    filtered = next(json.loads(e["payload"]) for e in events if e["type"] == "ranking_filtered")
    assert [c["cause"] for c in raw["proposal"]["candidates"]] == ["price_promo", "inventory"]
    assert "ranked cause needs cited supporting evidence: inventory" in raw["validation_errors"]
    assert filtered["removed"] == ["inventory"]
    assert [c["cause"] for c in filtered["proposal"]["candidates"]] == ["price_promo"]
    assert [e["type"] for e in events].count("ranking_validated") == 1


@pytest.mark.asyncio
async def test_an_invented_signal_id_still_fails_the_ranking_while_a_mix_up_is_repaired(tmp_path):
    db = tmp_path / "investigator.db"
    store = InvestigationStore(db)
    investigation_id = "INV-fabricated"
    assert store.start(investigation_id, "incident-fabricated") and store.claim(investigation_id)
    reply = json.dumps({"abstain": False, "candidates": [
        {"cause": "price_promo", "confidence": "low", "supports": ["price.change_in_log"],
         "contradicts": [], "rationale": "Claimed price change"},
        {"cause": "inventory", "confidence": "low", "supports": ["made.up_signal"],
         "contradicts": [], "rationale": "Invented signal"}]})
    result = await propose_ranking(
        investigation_id, {}, set(), "confirmed", get_spec(), model(FakeLLM(reply, reply), db), store,
    )
    assert not result.accepted
    events = store.events_after(0, investigation_id)
    repaired = json.loads(next(e["payload"] for e in events if e["type"] == "ranking_repaired"))
    assert repaired["removed_supports"] == {"price_promo": ["price.change_in_log"]}  # a mix-up is repaired and logged
    assert "unsupported citation for inventory: made.up_signal" in result.errors  # an invented id still fails the ranking
    assert store.get(investigation_id)["state"] == "awaiting_human_review"
    assert "ranking_validated" not in [e["type"] for e in store.events_after(0, investigation_id)]


def test_filter_preserves_remaining_model_order_and_unknown_cause_for_review():
    proposal = Ranking.model_validate({"abstain": False, "candidates": [
        {"cause": "latency", "confidence": "low", "supports": ["latency.deploy_in_log"], "rationale": "one"},
        {"cause": "inventory", "confidence": "low", "rationale": "no support"},
        {"cause": "price_promo", "confidence": "low", "supports": ["price.change_in_log"], "rationale": "two"},
        {"cause": "imaginary", "confidence": "low", "rationale": "unknown"}]})
    filtered = drop_uncited_candidates(proposal, get_spec())
    assert [candidate.cause for candidate in filtered.candidates] == ["latency", "price_promo", "imaginary"]
    assert len(proposal.candidates) == 4  # immutable raw model response


def test_filter_does_not_turn_empty_or_invalid_abstention_into_success():
    empty = Ranking.model_validate({"abstain": False, "candidates": [
        {"cause": "inventory", "confidence": "low", "rationale": "No evidence"}]})
    assert drop_uncited_candidates(empty, get_spec()).candidates == ()
    abstained = Ranking.model_validate({"abstain": True, "candidates": [
        {"cause": "inventory", "confidence": "low", "rationale": "Invalid abstention"}]})
    assert drop_uncited_candidates(abstained, get_spec()) == abstained


@pytest.mark.asyncio
async def test_invalid_ranking_hands_off_after_one_revision(tmp_path):
    db = tmp_path / "investigator.db"
    store = InvestigationStore(db)
    assert store.start("INV-fail", "incident-fail") and store.claim("INV-fail")
    reply = json.dumps({"abstain": False, "candidates": [{"cause": "imaginary", "confidence": "high",
                                                           "rationale": "made up"}]})
    fake = FakeLLM(reply, reply)
    result = await propose_ranking(
        "INV-fail", {}, set(), "confirmed", get_spec(), model(fake, db), store,
    )
    assert not result.accepted and store.get("INV-fail")["state"] == "awaiting_human_review"
    assert store.get("INV-fail")["model_calls"] == 2
    assert "unknown cause: imaginary" in result.errors
    assert [event["type"] for event in store.events_after(0, "INV-fail")].count("ranking_proposed") == 2
    assert "Previous proposal failed validation" in fake.requests[1]["messages"][1]["content"]
    assert "unknown cause: imaginary" in fake.requests[1]["messages"][1]["content"]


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


def test_repair_keeps_only_labelled_supports_and_sets_contradictions_from_the_labels():
    spec = get_spec()
    findings = {
        "price.change_in_log": SignalFinding(signal="price.change_in_log", label="supports", evidence_ids=("INV:E1",)),
        "price.change_in_data": SignalFinding(signal="price.change_in_data", label="contradicts", evidence_ids=("INV:E2",)),
        "ranking.change_in_log": SignalFinding(signal="ranking.change_in_log", label="supports", evidence_ids=("INV:E3",)),
    }
    proposal = Ranking.model_validate({"abstain": False, "candidates": [
        {"cause": "price_promo", "confidence": "low", "rationale": "x",
         "supports": ["price.change_in_log", "ranking.change_in_log"], "contradicts": ["ranking.change_in_log"]},
        {"cause": "inventory", "confidence": "low", "rationale": "invented id", "supports": ["nonsense"]},
        {"cause": "imaginary", "confidence": "low", "rationale": "unknown", "supports": ["price.change_in_log"]}]})
    repaired = repair_citations(proposal, findings, spec)
    price = repaired.candidates[0]
    assert price.supports == ("price.change_in_log",) and price.contradicts == ("price.change_in_data",)
    assert repaired.candidates[1] == proposal.candidates[1]  # an id that exists nowhere is a fabrication: not repaired
    assert repaired.candidates[2] == proposal.candidates[2]  # an unknown cause is left for the validator to reject
    assert proposal.candidates[0].supports[1] == "ranking.change_in_log"  # the raw proposal is untouched
    abstained = Ranking(abstain=True)
    assert repair_citations(abstained, findings, spec) is abstained
