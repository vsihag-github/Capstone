"""Rule-based baseline on hand-made telemetry: no model, at most 20 tool calls, deterministic, windows that fit the tools (T7)."""

import ast
from datetime import timedelta
from pathlib import Path

from rca.agent import rule_baseline
from rca.core.constants import OUTCOME_NOT_YET_CONFIRMABLE
from tools_fixture import FAULT_START, build, context

CORPUS = Path(__file__).resolve().parents[2] / "corpus"


def test_the_checklist_is_within_budget_reads_no_text_and_adds_the_two_ranker_tools(tmp_path):
    ctx = context(build(tmp_path), as_of=FAULT_START + timedelta(minutes=40))
    try:
        calls = rule_baseline.checks(ctx, CORPUS)
    finally:
        ctx.telemetry.close()
    tools = [c.tool for c in calls]
    assert len(calls) <= rule_baseline.MAX_TOOLS
    assert "config_diff" in tools and "replay_queries" in tools
    assert not {"search_docs", "search_evidence_text"} & set(tools)  # 0 retrieval, 0 embeddings


def test_windows_start_at_the_trigger_for_statistics_and_six_hours_back_for_the_log(tmp_path):
    ctx = context(build(tmp_path), as_of=FAULT_START + timedelta(minutes=40))
    try:
        calls = {c.tool: c.args for c in rule_baseline.checks(ctx, CORPUS)}
    finally:
        ctx.telemetry.close()
    assert calls["funnel_compare"]["start"].startswith(FAULT_START.isoformat()[:16])
    assert calls["change_log"]["start"].startswith((FAULT_START - timedelta(hours=6)).isoformat()[:16])
    assert calls["inventory_stats"]["category"] == "apparel"  # the primary slice is category:apparel


def test_run_is_deterministic_makes_no_llm_call_and_stays_in_budget(tmp_path):
    ctx = context(build(tmp_path), as_of=FAULT_START + timedelta(minutes=40))
    try:
        first, second = rule_baseline.run(ctx, CORPUS), rule_baseline.run(ctx, CORPUS)
    finally:
        ctx.telemetry.close()
    assert first.to_dict() == second.to_dict()
    assert first.llm_calls == 0 and first.tool_calls <= 20 and first.system == "rules"
    assert [c for c, _, _ in first.ranked].count("ranking") == 1 and len(first.ranked) == 7


def test_a_retest_that_cannot_decide_yet_is_not_yet_confirmable(tmp_path):
    ctx = context(build(tmp_path), as_of=FAULT_START + timedelta(minutes=9))
    try:
        result = rule_baseline.run(ctx, CORPUS)
    finally:
        ctx.telemetry.close()
    assert result.outcome == OUTCOME_NOT_YET_CONFIRMABLE


def test_the_system_modules_import_neither_a_model_gateway_nor_the_sealed_truth():
    for name in ("rule_baseline", "verdict", "verdict_signals", "attribution", "validator"):
        tree = ast.parse((Path(rule_baseline.__file__).parent / f"{name}.py").read_text())
        mods = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module} | {
            a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names
        }
        assert not [m for m in mods if m.startswith(("rca.llm", "rca.truth", "rca.harness"))], name
