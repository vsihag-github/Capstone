"""Retrieval is post-report only; an ungrounded model cannot pick a winner."""

import asyncio
from dataclasses import replace
from types import SimpleNamespace

import pytest

from rca.core.spec import get_spec
from rca.remediation.grounding import Selection, recommend
from rca.remediation.plan import propose
from rca.tools.base import Result, Status


def fixtures():
    spec = get_spec()
    report = {"incident_id": "INC-1", "outcome": "ranking", "validated": True, "incomplete": False,
              "retest": {"status": "confirmed"}, "claims": {"C1": {"evidence_id": "E1"}},
              "causes": [{"cause": "ranking", "level": "High", "claim_ids": ["C1"]}]}
    plan = propose(report, spec, fingerprint={"ranker_version": "v2"}, verified_active={"ranking": True},
                   targets={"ranking": {"target": "ranker v2", "params": {"expected_current": "v2", "to_version": "v1"}}})
    ctx = SimpleNamespace(corpus_path="index", spec=spec)
    return report, plan, ctx


class Gateway:
    def __init__(self, response):
        self.response = response
        self.calls = []

    async def chat_json(self, system, packet, purpose, investigation_id, budget, schema):
        self.calls.append((packet, purpose))
        return self.response


def run(report, plan, ctx, gateway):
    return asyncio.run(recommend(report, plan, ctx, gateway, "INV-1"))


def test_post_report_retrieval_grounds_advisory_choice(monkeypatch):
    report, plan, ctx = fixtures()
    calls = []

    def search(tool, args, context):
        calls.append((tool, args))
        return Result(status=Status.OK, data={"documents": [
            {"id": "rb-ranking", "type": "runbook", "text": "Rollback ranker with verification"}]})

    monkeypatch.setattr("rca.remediation.grounding.call_tool", search)
    gateway = Gateway(Selection(abstain=False, step_numbers=(1,), cited_document_ids=("rb-ranking",), rationale="Rollback"))
    chosen = run(report, plan, ctx, gateway)
    assert chosen.status == "selected" and chosen.winner == 1 and chosen.plan_hash == plan.hash
    assert calls[0][0] == "search_docs" and calls[0][1]["cause"] == "ranking"
    assert [purpose for _, purpose in gateway.calls] == ["remediation_queries", "rank_remediation"]
    assert "expected_current" not in gateway.calls[0][0]


@pytest.mark.parametrize("change", [{"validated": False}, {"incomplete": True}, {"retest": {"status": "waiting"}}])
def test_unverified_report_never_retrieves_or_calls_model(monkeypatch, change):
    report, plan, ctx = fixtures()
    monkeypatch.setattr("rca.remediation.grounding.call_tool", lambda *args: pytest.fail("retrieval too early"))
    gateway = Gateway(None)
    result = run(report | change, plan, ctx, gateway)
    assert result.status == "unavailable" and not gateway.calls


def test_remediation_query_ignores_device_variants_and_target(monkeypatch):
    report, plan, ctx = fixtures()
    calls = []

    def search(tool, args, context):
        calls.append(args)
        return Result(status=Status.NO_DATA)

    monkeypatch.setattr("rca.remediation.grounding.call_tool", search)
    gateway = Gateway(None)
    for device in ("ios", "android"):
        ctx.incident = SimpleNamespace(slices=(f"device:{device}",))
        varied = replace(plan, steps=(replace(plan.steps[0], target=f"device:{device}"),))
        assert asyncio.run(recommend(report, varied, ctx, gateway, "INV-1", model_queries=False)).status == "unavailable"
    assert calls[:2] == calls[2:]  # the same baseline queries whatever the device
    assert {call["cause"] for call in calls} == {"ranking"}
    assert not any(device in call["query"].lower() for call in calls for device in ("ios", "android"))
    assert not gateway.calls


def test_unusable_retrieval_and_invalid_citations_abstain(monkeypatch):
    report, plan, ctx = fixtures()
    monkeypatch.setattr("rca.remediation.grounding.call_tool", lambda *args: Result(status=Status.ERROR))
    gateway = Gateway(None)
    assert run(report, plan, ctx, gateway).status == "unavailable" and not gateway.calls
    monkeypatch.setattr("rca.remediation.grounding.call_tool", lambda *args: Result(
        status=Status.OK, data={"documents": [{"id": "rb-ranking", "type": "runbook", "text": "Review rollback"}]}))
    gateway.response = Selection(abstain=False, step_numbers=(1,), cited_document_ids=("invented",), rationale="Do it")
    assert run(report, plan, ctx, gateway).status == "unavailable"
    gateway.response = Selection(abstain=False, step_numbers=(2,), cited_document_ids=("rb-ranking",), rationale="Do it")
    assert run(report, plan, ctx, gateway).status == "unavailable"
    gateway.response = Selection(abstain=True)
    assert run(report, plan, ctx, gateway).status == "unavailable"
