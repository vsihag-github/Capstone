"""Historical-hint queries show who wrote them: code (original) or the model (LLM-generated)."""

import asyncio
import json
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from rca.agent import runner
from rca.agent.store import InvestigationStore
from rca.console.app import app
from rca.core.clock import FakeClock
from rca.tools.base import Evidence, Status
from tools_fixture import build, context

MODEL_QUERY = "pricing or promotion change followed by fewer carts; roll back and verify recovery"


class Model:
    """Answers the query step the way the gateway would, with the schema the caller asks for."""

    def __init__(self, queries):
        self.queries = queries

    async def chat_json(self, system, user, purpose, investigation_id, budget, schema):
        assert purpose == "incident_queries"
        return schema(queries=self.queries)


def _run(monkeypatch, tmp_path, gateway):
    folder = build(tmp_path)
    ctx = context(folder)
    store = InvestigationStore(folder / "investigator.db")
    searched = []

    def search(name, args, context):
        searched.append(args["query"])
        return Evidence(tool=name, args=args, as_of=context.as_of.isoformat(), status=Status.OK, summary="hint",
                        data={"version": "v1", "documents": []})

    monkeypatch.setattr(runner, "call_tool", search)
    try:
        assert store.start("INV-1", "incident-1") and store.claim("INV-1")
        store.event("INV-1", "ranking_proposed", {"revision": 1, "proposal": {"candidates": [{"cause": "price_promo"}]}})
        asyncio.run(runner.retrieve_historical_hints("INV-1", store, ctx, ctx.spec, gateway))
    finally:
        ctx.telemetry.close()
    events = {e["type"]: json.loads(e["payload"]) for e in store.events_after(0, "INV-1")}
    return events, searched


def test_model_queries_are_recorded_as_llm_after_the_original_ones(monkeypatch, tmp_path):
    events, searched = _run(monkeypatch, tmp_path, Model({"price_promo": (MODEL_QUERY,)}))
    queries = events["historical_hints_result"]["queries"]
    assert queries[-1] == {"text": MODEL_QUERY, "source": "llm"}
    assert len(queries) >= 2 and all(q["source"] == "original" for q in queries[:-1])
    assert searched == [q["text"] for q in queries]  # what was recorded is exactly what was searched
    assert events["historical_hints_started"]["queries"] == queries


def test_without_a_model_every_query_is_original(monkeypatch, tmp_path):
    events, _ = _run(monkeypatch, tmp_path, Model({}))
    queries = events["historical_hints_result"]["queries"]
    assert queries and all(q["source"] == "original" for q in queries)


def test_a_model_query_that_fails_validation_is_neither_searched_nor_shown(monkeypatch, tmp_path):
    events, searched = _run(monkeypatch, tmp_path, Model({"price_promo": ("slow on ios after 31 percent drop",)}))
    assert all(q["source"] == "original" for q in events["historical_hints_result"]["queries"])
    assert "slow on ios after 31 percent drop" not in searched


def _page(tmp_path, *events):
    store = InvestigationStore(tmp_path / "investigator.db", FakeClock(datetime(2026, 1, 1, tzinfo=UTC)))
    store.start("INV-q", "23")
    store.claim("INV-q")
    for kind, payload in events:
        store.event("INV-q", kind, payload)
    previous = app.state.investigations
    app.state.investigations = store
    try:
        page = TestClient(app).get("/investigations/INV-q")
    finally:
        app.state.investigations = previous
    assert page.status_code == 200
    return page.text


def test_the_page_labels_each_query_and_counts_them(tmp_path):
    queries = [{"text": "incident symptoms; stage: add_to_cart", "source": "original"},
               {"text": "<script>alert(1)</script> rollback", "source": "llm"}]
    page = _page(
        tmp_path,
        ("historical_hints_started", {"query": "joined", "queries": queries, "as_of": "2025-12-31"}),
        ("historical_hints_result", {"query": "joined", "queries": queries, "as_of": "2025-12-31", "status": "ok",
                                     "version": "v1", "documents": []}),
    )
    assert "query-source-original" in page and "query-source-llm" in page
    assert ">Original</span>" in page and ">LLM-generated</span>" in page
    assert "1 original (built by code from the spec)" in page
    assert "1 LLM-generated (suggested by the model, checked by code)" in page
    assert "2 queries: 1 original, 1 LLM-generated" in page  # the event trace
    assert "&lt;script&gt;" in page and "<script>alert" not in page  # a model-written query is escaped like any other text


def test_an_older_run_says_the_source_was_not_recorded(tmp_path):
    page = _page(tmp_path, ("historical_hints_result", {
        "query": "incident symptoms; stage: add_to_cart", "as_of": "2025-12-31", "status": "ok", "version": "v1",
        "documents": []}))
    assert "Source not recorded" in page and "1 source not recorded (older run)" in page
    assert "query-source-original" not in page and ">LLM-generated</span>" not in page
    # "0 original" would read as "nobody wrote any" when the truth is "unknown"
    assert "0 original" not in page and "0 LLM-generated" not in page


def test_a_new_run_with_no_model_queries_says_so_with_a_zero(tmp_path):
    queries = [{"text": "incident symptoms; stage: add_to_cart", "source": "original"}]
    page = _page(tmp_path, ("historical_hints_result", {
        "query": "x", "queries": queries, "as_of": "2025-12-31", "status": "ok", "version": "v1", "documents": []}))
    assert "1 original (built by code from the spec)" in page and "0 LLM-generated" in page
    queries_section = page.split("Search queries")[1].split("Index details")[0].lower()
    assert "source not recorded" not in queries_section  # every query here is labelled
