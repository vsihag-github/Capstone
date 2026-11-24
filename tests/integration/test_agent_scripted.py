"""The agent on the 13 scripted incidents of spec/incidents/checklist.toml, offline, on the real simulator. Synthetic data.

The same worlds as tests/integration/test_rule_baseline_scripted.py (each incident injected 60 minutes into a continued simulation,
as of 70 minutes after the onset), never a gold item. No real model: the fake model is either a no-op (stops planning, confirms,
writes one claim) or adversarial (random faults). What this shows offline is only plumbing, not quality:

* with a no-op model the agent gives the rule-based baseline's outcome on every incident (it starts from the same checks and the
  verdict engine decides), so the agent loop cannot lose what the baseline has;
* the runbook planner in planner-only mode makes no model call at all and also matches the baseline;
* an adversarial model never breaks the step cap (10), the tool cap (20) or the defined end states.
"""

import asyncio
import random
import shutil

import pytest

import agent_fixture as af
import s2_world as world
from rca.agent import graph, rule_baseline
from rca.agent.prompts import AgentConfig
from rca.agent.validator import validate_report
from rca.core.spec import load_spec

AS_OF = 130
INCIDENTS = [i.id for i in load_spec().checklist.incident]


def _fault(rng: random.Random, node: str, payload: dict):
    if rng.random() < 0.5:
        return rng.choice(["", "{", "x" * 9000, 500, 429, af.plan("drop_table", "change_log"), af.critic("weather")])
    return af.simple(node, payload)


@pytest.fixture(scope="module")
def runs(real_history_folder, tmp_path_factory):
    out = {}
    for label in INCIDENTS:
        work = tmp_path_factory.mktemp(label)
        data = world.build(real_history_folder, work, label, 60, 3, 1)
        opened = world.open_incident(data, AS_OF)
        ctx = opened.ctx
        try:
            rules = rule_baseline.run(ctx, af.CORPUS)
            noop_llm = af.ScriptedLLM(af.simple)
            noop = asyncio.run(graph.investigate(ctx, af.CORPUS, af.gateway(noop_llm), f"{label}-noop"))
            book = asyncio.run(
                graph.investigate(
                    ctx,
                    af.CORPUS,
                    af.gateway(af.ScriptedLLM(af.simple)),
                    f"{label}-runbook",
                    cfg=AgentConfig(mode="planner_only", planner_rule="runbook"),
                )
            )
            rng = random.Random(label)
            bad_llm = af.ScriptedLLM(lambda n, p, rng=rng: _fault(rng, n, p))
            bad = asyncio.run(graph.investigate(ctx, af.CORPUS, af.gateway(bad_llm), f"{label}-bad", rag=False))
            out[label] = {"rules": rules, "noop": (noop, noop_llm), "runbook": book, "bad": (bad, bad_llm), "spec": ctx.spec}
        finally:
            ctx.telemetry.close()
        shutil.rmtree(work, ignore_errors=True)
    return out


@pytest.mark.parametrize("label", INCIDENTS)
def test_a_no_op_model_keeps_the_rule_based_outcome(runs, label):
    rules, (agent, llm) = runs[label]["rules"], runs[label]["noop"]
    assert agent.outcome == rules.outcome and [c for c, _, _ in agent.ranked[:3]] == [c for c, _, _ in rules.ranked[:3]]
    assert agent.llm_calls == len(llm.requests) <= 10 and agent.tool_calls <= 20 and not agent.incomplete
    records = dict(zip(agent.evidence_ids, agent.evidence, strict=True))
    assert validate_report(agent.report, records, runs[label]["spec"]) == []


@pytest.mark.parametrize("label", INCIDENTS)
def test_the_runbook_planner_makes_no_model_call_and_matches_the_baseline(runs, label):
    book = runs[label]["runbook"]
    assert book.llm_calls == 0 and book.outcome == runs[label]["rules"].outcome and book.report_source == "template"


@pytest.mark.parametrize("label", INCIDENTS)
def test_an_adversarial_model_never_breaks_the_caps_or_the_end_states(runs, label):
    bad, llm = runs[label]["bad"]
    assert bad.llm_calls == len(llm.requests) <= 10 and bad.tool_calls <= 20
    assert bad.incomplete == (bad.outcome == graph.INCOMPLETE)
    assert bad.incomplete or bad.report is not None
    assert "search_docs" not in [e.tool for e in bad.evidence]
