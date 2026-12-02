"""Remediation search queries: a deterministic baseline that a model can only add to."""

import asyncio

import pytest
from tests.unit.test_remediation_grounding import fixtures

from rca.core.spec import get_spec
from rca.llm.gateway import ModelOutputInvalid, ModelUnavailable
from rca.rag.embedtext import slice_vocabulary
from rca.remediation.grounding import Selection, recommend
from rca.remediation.queries import ExtraQueries, baseline_queries, extra_queries, valid_queries
from rca.tools.base import Result, Status
from rca.tools.text import MAX_QUERY_CHARS

SPEC = get_spec()
ACTIONABLE = [cause for cause, entry in SPEC.causes.cause.items() if entry.action]
GOOD = "ranker configuration change followed by lower click share; roll back and verify recovery"


class Gateway:
    """Answers the query step and the ranking step differently, as the real gateway would for each schema."""

    def __init__(self, queries=None, ranking=None, fail=None):
        self.queries, self.ranking, self.fail, self.calls = queries, ranking, fail, []

    async def chat_json(self, system, packet, purpose, investigation_id, budget, schema):
        self.calls.append(purpose)
        if purpose == "remediation_queries":
            if self.fail:
                raise self.fail
            return self.queries
        return self.ranking


@pytest.mark.parametrize("cause", ACTIONABLE)
def test_baseline_queries_are_stable_bounded_and_device_agnostic(cause):
    queries = baseline_queries(SPEC, cause)
    assert queries == baseline_queries(SPEC, cause) and len(queries) == 2 and len(set(queries)) == 2
    for query in queries:
        assert 12 <= len(query) <= MAX_QUERY_CHARS and not any(ch.isdigit() for ch in query)
        assert not (set(query.lower().replace(";", " ").split()) & slice_vocabulary(SPEC))
    assert cause in queries[0] and SPEC.actions.action[SPEC.causes.cause[cause].action].what.split()[0] in queries[1]


def test_validation_keeps_only_plain_mechanism_queries_of_this_cause():
    taken = {q.lower() for q in baseline_queries(SPEC, "ranking")}
    candidates = (
        GOOD,
        "ranking regression on ios after the update",  # a device
        "ranker change dropped click share by 31 percent",  # a figure
        "payment route failure and the payment_route_switch fix",  # another cause and its action
        "traffic mix campaign shift",  # another cause
        "too short",
        "x" * (MAX_QUERY_CHARS + 1),
        GOOD.upper(),  # a repeat
        taken.copy().pop(),  # already searched
        "roll back the ranker config and verify click share recovers",
        "revert the ranker weights to the previous version safely",
    )
    kept = valid_queries(SPEC, "ranking", candidates, taken)
    assert kept == [GOOD, "roll back the ranker config and verify click share recovers"]  # capped at two


def test_a_causes_own_words_are_allowed():
    own = "roll back the ranker config; ranking regression recovery"
    assert valid_queries(SPEC, "ranking", (own,), set()) == [own]


@pytest.mark.parametrize(
    "query",
    [
        "fix it with payment_route_switch and verify",
        "fix it with payment route switch and verify",
        "price_promo issue so revert the price change",
    ],
)
def test_another_causes_id_or_action_is_rejected_in_either_spelling(query):
    assert valid_queries(SPEC, "ranking", (query,), set()) == []


def _extra(gateway, causes=("ranking",)):
    report = {"causes": [{"cause": "ranking", "level": "High"}]}
    return asyncio.run(extra_queries(report, SPEC, list(causes), gateway, "INV", budget=None))


def test_model_queries_are_validated_per_cause():
    answer = ExtraQueries(queries={"ranking": (GOOD, "ios ranker rollback"), "latency": (GOOD,)})
    assert _extra(Gateway(queries=answer)) == {"ranking": [GOOD]}  # a cause the code did not ask about is ignored


@pytest.mark.parametrize("failure", [ModelUnavailable("down"), ModelOutputInvalid("bad json")])
def test_a_failing_model_step_adds_nothing(failure):
    assert _extra(Gateway(fail=failure)) == {}


def test_a_reply_of_the_wrong_kind_adds_nothing():
    assert _extra(Gateway(queries=Selection(abstain=True))) == {}


def _recommend(monkeypatch, gateway, *, status=Status.OK, **options):
    report, plan, ctx = fixtures()
    searched = []

    def search(tool, args, context):
        searched.append(args["query"])
        return Result(status=status, data={"documents": [{"id": "rb-ranking", "type": "runbook", "text": "Rollback ranker"}]})

    monkeypatch.setattr("rca.remediation.grounding.call_tool", search)
    return asyncio.run(recommend(report, plan, ctx, gateway, "INV-1", **options)), searched


def test_baseline_is_searched_first_and_model_queries_are_added(monkeypatch):
    ranking = Selection(abstain=False, step_numbers=(1,), cited_document_ids=("rb-ranking",), rationale="Rollback")
    result, searched = _recommend(monkeypatch, Gateway(ExtraQueries(queries={"ranking": (GOOD,)}), ranking))
    assert searched[:2] == baseline_queries(SPEC, "ranking") and searched[2:] == [GOOD]
    assert result.status == "selected" and [q.text for q in result.queries] == searched
    assert [q.source.value for q in result.queries] == ["original", "original", "llm"]  # baseline first, then the model's


def test_if_the_model_step_fails_the_baseline_results_still_decide(monkeypatch):
    ranking = Selection(abstain=False, step_numbers=(1,), cited_document_ids=("rb-ranking",), rationale="Rollback")
    result, searched = _recommend(monkeypatch, Gateway(ranking=ranking, fail=ModelUnavailable("down")))
    assert result.status == "selected" and searched == baseline_queries(SPEC, "ranking")


def test_extra_query_can_find_documents_when_baseline_has_no_matches(monkeypatch):
    report, plan, ctx = fixtures()
    searched = []

    def search(tool, args, context):
        searched.append(args["query"])
        if args["query"] != GOOD:
            return Result(status=Status.NO_DATA, data={"documents": []})
        return Result(status=Status.OK, data={"documents": [
            {"id": "rb-ranking", "type": "runbook", "text": "Review rollback and verify recovery"}]})

    monkeypatch.setattr("rca.remediation.grounding.call_tool", search)
    ranking = Selection(abstain=False, step_numbers=(1,), cited_document_ids=("rb-ranking",), rationale="Rollback")
    gateway = Gateway(queries=ExtraQueries(queries={"ranking": (GOOD,)}), ranking=ranking)
    result = asyncio.run(recommend(report, plan, ctx, gateway, "INV-1"))
    assert result.status == "selected" and searched == [*baseline_queries(SPEC, "ranking"), GOOD]
    assert gateway.calls == ["remediation_queries", "rank_remediation"]


def test_no_model_call_is_spent_on_queries_when_search_itself_fails(monkeypatch):
    gateway = Gateway()
    result, searched = _recommend(monkeypatch, gateway, status=Status.ERROR)
    assert result.status == "unavailable" and gateway.calls == [] and len(searched) == 2


def test_model_queries_can_be_switched_off(monkeypatch):
    ranking = Selection(abstain=False, step_numbers=(1,), cited_document_ids=("rb-ranking",), rationale="Rollback")
    gateway = Gateway(ranking=ranking)
    _, searched = _recommend(monkeypatch, gateway, model_queries=False)
    assert gateway.calls == ["rank_remediation"] and searched == baseline_queries(SPEC, "ranking")
