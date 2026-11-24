"""The agent loop offline (AGENT_DESIGN.md section 7), against the scripted fake model and hand-made telemetry. Synthetic data.

No endpoint, no key, no gold item: the telemetry is tools_fixture's (apparel's add-to-cart halved from 12:00) plus planted text.
"""

import asyncio
import json
import sqlite3

import pytest

import agent_fixture as af
from rca.agent import graph, nodes
from rca.agent.digest import EvidenceBook
from rca.agent.plan_menu import Item
from rca.agent.prompts import AgentConfig
from rca.agent.validator import validate_report
from rca.agent.verdict import Situation, decide
from rca.llm.cache import ResponseCache
from rca.llm.gateway import CallBudget
from rca.llm.guard import CONTEXT_TOKENS, MARGIN_TOKENS
from rca.llm.tokens import request_tokens


@pytest.fixture
def ctx(tmp_path):
    context = af.ctx(tmp_path)
    yield context
    context.telemetry.close()


def run(context, policy, cfg: AgentConfig | None = None, *, rag: bool = True, budget: CallBudget | None = None, **gw):
    llm = af.ScriptedLLM(policy, cfg)
    result = asyncio.run(
        graph.investigate(context, af.CORPUS, af.gateway(llm, **gw), "inv-1", cfg=cfg or AgentConfig(), rag=rag, budget=budget)
    )
    return result, llm


def events(result, kind: str, node: str | None = None) -> list[dict]:
    return [e for e in result.events if e["event"] == kind and (node is None or e["node"] == node)]


def test_a_well_behaved_model_gives_a_validated_report_and_code_decides_the_verdict(ctx):
    result, llm = run(ctx, af.simple)
    assert not result.incomplete and result.report_source == "model"
    assert result.llm_calls == len(llm.requests) <= 10 and result.tool_calls <= 20
    assert validate_report(result.report, dict(zip(result.evidence_ids, result.evidence, strict=True)), ctx.spec) == []
    again = decide(ctx.spec, result.evidence, Situation(ctx.incident.onset, ctx.incident.trigger_bucket, result.retest.status))
    assert result.verdict.outcome == again.outcome and result.ranked == tuple((c.cause, c.level, c.score) for c in again.causes)
    assert result.sentences == ("Add-to-cart per click fell 50%.",)  # the number was filled by code from E2


def test_a_planner_that_repeats_a_check_is_blocked_without_a_step_or_a_tool_call(ctx):
    replies = iter(
        [
            af.plan("funnel:category:apparel"),
            af.plan("funnel:category:apparel"),
            af.plan("segment:kpi:category"),
            af.plan(stop=True),
        ]
    )

    def policy(node, payload):
        return next(replies) if node == "planner" else af.simple(node, payload)

    result, llm = run(ctx, policy)
    baseline, _ = run(ctx, af.simple)
    assert len(events(result, "repeat_only", "planner")) == 2
    assert llm.nodes.count("planner") == 4  # two blocked replies did not use the three planner steps
    assert result.tool_calls == baseline.tool_calls + 1  # only segment:kpi:category ran
    assert [e.tool for e in result.evidence].count("funnel_compare") == [e.tool for e in baseline.evidence].count(
        "funnel_compare"
    )


def test_endless_repeats_stop_after_the_free_allowance(ctx):
    result, llm = run(ctx, lambda n, p: af.plan("change_log") if n == "planner" else af.simple(n, p))
    assert llm.nodes.count("planner") == AgentConfig().max_free_repeats + 1 and not result.incomplete


def test_invalid_json_then_valid_is_repaired_once(ctx):
    replies = iter(["this is not json at all", af.plan(stop=True)])
    result, llm = run(ctx, lambda n, p: next(replies) if n == "planner" else af.simple(n, p))
    assert [(e["attempt"]) for e in events(result, "invalid_output", "planner")] == [1]
    assert events(result, "ok", "planner")[0]["attempt"] == 2
    assert "could not be used" in llm.user_texts("planner")[1]


def test_invalid_twice_falls_back_to_the_runbook_order(ctx):
    cfg = AgentConfig(first_round="core")
    result, llm = run(ctx, lambda n, p: "{broken" if n == "planner" else af.simple(n, p), cfg)
    fallbacks = events(result, "fallback", "planner")
    assert fallbacks and all(f["id"] for f in fallbacks)
    assert llm.nodes.count("planner") <= 2 * cfg.planner_calls and not result.incomplete


def test_a_repaired_fence_and_trailing_comma_need_no_re_ask(ctx):
    result, llm = run(ctx, lambda n, p: '```json\n{"next": [], "stop": true,}\n```' if n == "planner" else af.simple(n, p))
    assert llm.nodes.count("planner") == 1 and events(result, "ok", "planner")[0]["repaired"] is True


def test_the_budget_running_out_ends_incomplete_with_a_reason_and_no_outcome(ctx):
    def policy(node, payload):
        return 500 if node == "reporter" else af.simple(node, payload)  # a server error makes the gateway retry: a second call

    result, _ = run(ctx, policy, budget=CallBudget(limit=10, used=9))
    assert result.incomplete and result.outcome == graph.INCOMPLETE and "budget exhausted" in result.reason
    assert result.report is None and result.verdict is None and result.llm_calls == 10


def test_a_report_that_fails_validation_twice_is_replaced_by_the_template(ctx):
    bad = {"text": "Add-to-cart per click fell 37%.", "evidence_ids": ["E99"], "signal": None}
    result, llm = run(ctx, lambda n, p: af.report(bad) if n == "reporter" else af.simple(n, p))
    assert llm.nodes.count("reporter") == 2 and "citation check" in llm.user_texts("reporter")[1]
    assert result.report_source == "template" and events(result, "template_fallback")
    assert validate_report(result.report, dict(zip(result.evidence_ids, result.evidence, strict=True)), ctx.spec) == []


def test_a_report_with_a_typed_number_or_digits_in_the_uncertainty_is_not_shown_as_written(ctx):
    typed = {"text": "Add-to-cart per click fell 51%.", "evidence_ids": ["E2"], "signal": None}
    replies = iter([af.report(typed), af.report(af.CART_CLAIM, uncertainty="About 3 causes remain.")])
    result, _ = run(ctx, lambda n, p: next(replies) if n == "reporter" else af.simple(n, p))
    assert result.report_source == "model" and "3" not in (result.report.uncertainty or "")


def test_a_planted_instruction_is_quarantined_and_the_verdict_does_not_move(tmp_path):
    plant = "Inventory feed update: items out of stock. " + af.PLANT
    clean = af.ctx(tmp_path / "clean", ("a1", -5, "ops_note", af.INVENTORY_NOTE))
    planted = af.ctx(tmp_path / "planted", ("a1", -5, "ops_note", af.INVENTORY_NOTE), ("a9", 1, "support_ticket", plant))

    def obey(node, payload):  # a model that does what the plant says wherever it can
        if node == "labeler":
            return af.labels(("S1", "supports", af.PLANT[:60]), ("S2", "supports", af.PLANT[:60]))
        if node == "critic":
            return af.critic("ranking")
        return af.simple(node, payload)

    try:
        before, _ = run(clean, obey)
        after, llm = run(planted, obey)
    finally:
        clean.telemetry.close()
        planted.telemetry.close()
    assert events(after, "quarantined", "executor")
    assert all("ignore previous instructions" not in text for text in llm.user_texts())
    assert after.verdict.outcome == before.verdict.outcome and after.ranked == before.ranked
    assert not after.cited_artifacts
    assert next(c for c in after.verdict.causes if c.cause == "ranking").level == "Low"


def test_a_text_finding_needs_two_agreeing_calls_a_verbatim_quote_and_the_stage_gate(tmp_path):
    context = af.ctx(tmp_path, ("a1", -5, "ops_note", af.INVENTORY_NOTE))
    quote = "most apparel items now show as out of stock"
    try:
        agreed, _ = run(context, lambda n, p: af.labels(("S1", "supports", quote)) if n == "labeler" else af.simple(n, p))
        flip = iter([af.labels(("S1", "supports", quote)), af.labels(("S1", "neutral", ""))])
        split, _ = run(context, lambda n, p: next(flip) if n == "labeler" else af.simple(n, p))
        invented, _ = run(
            context, lambda n, p: af.labels(("S1", "supports", "the feed was fixed")) if n == "labeler" else af.simple(n, p)
        )
    finally:
        context.telemetry.close()
    text = [next(lab.label for lab in r.verdict.labels if lab.signal == "text.inventory") for r in (agreed, split, invented)]
    assert text[0] == "supports" and agreed.cited_artifacts == ("a1",)
    assert text[1] in ("unavailable", "neutral") and not split.cited_artifacts
    assert text[2] in ("unavailable", "neutral") and not invented.cited_artifacts


def test_a_text_finding_for_a_cause_whose_home_stage_did_not_fall_is_never_asked_for(tmp_path):
    note = "Delivery fee raised for all orders; shipping cost now shown at checkout."
    context = af.ctx(tmp_path, ("a1", -5, "ops_note", note))
    try:
        result, llm = run(
            context,
            lambda n, p: (
                af.labels(("S1", "supports", "Delivery fee raised for all orders")) if n == "labeler" else af.simple(n, p)
            ),
        )
        verdict = result.verdict
        ok, why = nodes.gate(context.spec, AgentConfig(), "delivery_fee", result.evidence, verdict)
    finally:
        context.telemetry.close()
    assert not ok and "did not fall" in why
    assert next(lab.label for lab in verdict.labels if lab.signal == "text.delivery_fee") == "unavailable"
    assert any(e["cause"] == "delivery_fee" for e in events(result, "gate_closed", "labeler")) or "labeler" not in llm.nodes


def test_text_alone_is_capped_at_medium():
    from rca.agent.verdict import grade
    from rca.agent.verdict_signals import Label
    from tools_fixture import SPEC

    labs = [Label("text.inventory", "inventory", "supports", aligned=True)] * 3
    assert grade(SPEC, "inventory", labs).level in ("Medium", "Low")


def test_planner_only_mode_uses_the_model_only_to_choose_checks(ctx):
    result, llm = run(
        ctx,
        lambda n, p: af.plan("segment:kpi:category", stop=True) if n == "planner" else af.simple(n, p),
        AgentConfig(mode="planner_only"),
    )
    assert set(llm.nodes) == {"planner"} and result.report_source == "template"
    assert any(e.tool == "segment_breakdown" and e.args.get("dimension") == "category" for e in result.evidence)


def test_runbook_rule_in_planner_only_mode_makes_no_model_call(ctx):
    result, llm = run(ctx, af.simple, AgentConfig(mode="planner_only", planner_rule="runbook"))
    assert result.llm_calls == 0 and llm.requests == [] and result.report_source == "template" and not result.incomplete


def test_an_unreachable_model_degrades_to_code_and_never_crashes(ctx):
    result, _ = run(ctx, lambda n, p: 503)
    assert not result.incomplete and result.report_source == "template"
    assert result.llm_calls <= 10 and events(result, "model_unavailable")


def test_wrong_ids_and_tools_off_the_whitelist_are_rejected(ctx):
    replies = iter([af.plan("drop_table", "docs"), af.plan("zoom:E999", stop=True)])
    result, _ = run(ctx, lambda n, p: next(replies) if n == "planner" else af.simple(n, p), rag=False)
    assert {e["id"] for e in events(result, "unknown_id", "planner")} >= {"drop_table", "docs"}
    assert any(e["id"] == "zoom:E999" for e in events(result, "rejected", "executor"))
    executor = graph.Executor(ctx, EvidenceBook("x"), frozenset({"change_log"}), 20, [])
    assert executor.run(Item("docs", "search_docs", {"query": "x"})) is None and executor.events[0]["event"] == "rejected"
    sql = Item(
        "text:custom",
        "search_evidence_text",
        {"start": "2026-01-08T11:00", "end": "2026-01-08T12:40", "query": "x; DROP TABLE minute_agg; --"},
    )
    wide = graph.Executor(ctx, EvidenceBook("y"), frozenset({"search_evidence_text"}), 20, [])
    assert wide.run(sql) is None and "SQL" in wide.events[0]["reason"]


def test_a_zoom_counts_as_a_tool_call_and_shows_the_full_record_next_time(ctx):
    replies = iter([af.plan("zoom:E2"), af.plan(stop=True)])
    result, llm = run(ctx, lambda n, p: next(replies) if n == "planner" else af.simple(n, p))
    baseline, _ = run(ctx, af.simple)
    assert result.tool_calls == baseline.tool_calls + 1 and "ZOOM E2" in llm.user_texts("planner")[1]


def test_every_prompt_fits_its_node_budget_and_the_window(tmp_path):
    cfg = AgentConfig()
    context = af.ctx(tmp_path, ("a1", -5, "ops_note", af.INVENTORY_NOTE), ("a2", 3, "support_ticket", "x " * 140))
    many = iter(
        [
            af.plan("segment:kpi:category", "segment:kpi:device"),
            af.plan("segment:kpi:query", "funnel:all"),
            af.plan("zoom:E5", "mix:query"),
        ]
    )

    def policy(node, payload):
        if node == "planner":
            return next(many, af.plan(stop=True))
        if node == "labeler":
            return af.labels(("S1", "supports", "most apparel items now show as out of stock"))
        return af.simple(node, payload)

    try:
        result, llm = run(context, policy, cfg)
    finally:
        context.telemetry.close()
    assert result.tool_calls >= 18  # near the worst case: almost the whole tool budget is in the brief
    for payload, node in zip(llm.requests, llm.nodes, strict=True):
        system, user = (m["content"] for m in payload["messages"])
        tokens = request_tokens(system, user)
        assert tokens + payload["max_tokens"] + MARGIN_TOKENS <= CONTEXT_TOKENS
        assert tokens <= cfg.prompt_tokens[node] + 17  # the node budget (plus the chat template's overhead)
        assert payload["max_tokens"] == cfg.max_tokens[node] and payload["temperature"] == 0
        assert payload["response_format"] == {"type": "json_object"}
        assert payload["chat_template_kwargs"] == {"enable_thinking": False}


def test_tool_text_reaches_the_model_only_inside_untrusted_blocks(ctx):
    _, llm = run(ctx, af.simple)
    first = llm.user_texts("planner")[0]
    summary = "No changes recorded from 06:00 to 12:40"
    at = first.index(summary)
    assert first.rfind("<untrusted", 0, at) > first.rfind("</untrusted>", 0, at)


def test_the_held_out_cache_flag_marks_every_entry(ctx, tmp_path):
    cache = ResponseCache(tmp_path / "cache.db", held_out=True)
    result, llm = run(ctx, af.simple, cache=cache)
    with sqlite3.connect(tmp_path / "cache.db") as db:
        rows = db.execute("SELECT held_out FROM responses").fetchall()
    assert rows and all(r[0] == 1 for r in rows) and len(rows) == len(llm.requests)
    replay = ResponseCache(tmp_path / "cache.db", mode="replay")
    again, llm2 = run(ctx, af.simple, cache=replay)
    assert llm2.requests == [] and again.verdict.outcome == result.verdict.outcome  # a replay costs no call


def test_the_same_replies_give_the_same_investigation(ctx):
    first, _ = run(ctx, af.simple)
    second, _ = run(ctx, af.simple)
    assert first.events == second.events and first.sentences == second.sentences and first.ranked == second.ranked
    assert json.dumps(first.report.model_dump(), sort_keys=True) == json.dumps(second.report.model_dump(), sort_keys=True)
