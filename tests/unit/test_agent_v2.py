"""Agent v2 offline (AGENT_V2_PROTOCOL.md): config-gated, default off, v1 byte-identical; the fresh held-out set's tooling and
guards. Scripted fake model and hand-made telemetry only (tools_fixture: apparel's add-to-cart halved from 12:00). Synthetic."""

import asyncio
import json
import re
from pathlib import Path

import pytest

import agent_fixture as af
from rca.agent import graph, text_v2
from rca.agent.prompts import AgentConfig, config_hash, from_dict, load_config
from rca.harness import fresh, guards

ROOT = Path(__file__).resolve().parents[2]
V1_FILE = ROOT / "docs" / "review" / "configs" / "dev-final-v1.json"
V1_HASH = "4505867973c78d06267df31c6b2e38e7151353bc31b08b3c395789604cf0ef14"  # agent_tuning_report.md, recorded before v2
DEFAULT_HASH = "ab9dba97cec135bd33dfabec93bc3a6bc0c6d511552fface21f4f44ec3df91c0"  # agent_dev_report.md
PRICE_NOTE = "Overnight price update: apparel prices raised sharply and the promo code expired."
STOCK_QUOTE = "most apparel items now show as out of stock"


def v2() -> AgentConfig:
    return from_dict(text_v2.v2_overrides(), base=load_config(V1_FILE))


def is_multi(payload: dict, cfg: AgentConfig) -> bool:
    return payload["messages"][0]["content"] == cfg.prompts_v2.get("labeler_multi")


def multi(*rows: tuple[str, str, str]) -> str:
    return json.dumps({"labels": [{"snippet": s, "cause": c, "quote": q} for s, c, q in rows]})


def snippet_key(payload: dict, needle: str) -> str:
    """The S-key the brief gave the snippet that contains `needle` (keys follow the pooled order)."""
    user = payload["messages"][1]["content"]
    return re.findall(r"^(S\d+) \(", user[: user.index(needle)], re.MULTILINE)[-1]


@pytest.fixture
def two_notes(tmp_path):
    context = af.ctx(tmp_path, ("a1", -5, "ops_note", af.INVENTORY_NOTE), ("a2", -3, "release_note", PRICE_NOTE))
    yield context
    context.telemetry.close()


def run(context, policy, cfg: AgentConfig):
    llm = af.ScriptedLLM(policy, cfg)
    return asyncio.run(graph.investigate(context, af.CORPUS, af.gateway(llm), "inv-v2", cfg=cfg)), llm


def honest(cfg: AgentConfig, cause: str = "inventory", quote: str = STOCK_QUOTE, second: tuple | None = None):
    """A model that labels the stock note as `cause` (both calls agree unless `second` gives the second call's row)."""
    calls = []

    def policy(node, payload):
        if is_multi(payload, cfg):
            key = snippet_key(payload, quote) if quote in payload["messages"][1]["content"] else "S1"
            row = second if (second and calls) else (key, cause, quote)
            calls.append(row)
            return multi(row)
        return af.simple(node, payload)

    return policy


# ------------------------------------------------------------------------------------------------ v1 stays byte-identical
def test_the_v1_hashes_and_files_are_unchanged_by_the_v2_fields():
    assert config_hash(load_config(V1_FILE)) == V1_HASH
    assert config_hash(AgentConfig()) == DEFAULT_HASH
    assert not {"text_mode", "critic_first", "custom_query", "prompts_v2", "text_candidates", "lenient_ids"} & set(
        AgentConfig().to_dict()
    )


def test_a_v2_config_must_carry_its_labeler_prompt_and_only_known_v2_keys():
    with pytest.raises(ValueError, match="labeler_multi"):
        from_dict({"text_mode": "candidates"})
    with pytest.raises(ValueError, match="unknown prompts_v2"):
        from_dict({"prompts_v2": {"judge": "x"}})
    cfg = v2()
    assert cfg.version == "agent-v2" and cfg.text_mode == "candidates" and cfg.first_round == "core"
    assert config_hash(cfg) != V1_HASH and "text_mode" in cfg.to_dict()


def test_v1_reads_text_for_the_leader_only_so_the_true_challenger_is_never_read(two_notes):
    cfg = load_config(V1_FILE)
    seen = []

    def policy(node, payload):
        if node == "labeler":
            seen.append(payload["messages"][1]["content"])
            return af.labels(("S1", "supports", STOCK_QUOTE))
        return af.simple(node, payload)

    result, _ = run(two_notes, policy, cfg)
    assert seen and all(text.startswith("CAUSE price_promo") for text in seen)  # the leader's text only
    assert not result.cited_artifacts and result.ranked[0][0] == "price_promo"


# ----------------------------------------------------------------------------------------------------------- v2 text step
def test_v2_reads_the_challengers_text_and_a_gated_agreed_verbatim_finding_reaches_the_verdict(two_notes):
    cfg = v2()
    result, llm = run(two_notes, honest(cfg), cfg)
    assert llm.nodes.count("unknown") == 2  # one agreement pair of the multi-cause labeler
    assert result.cited_artifacts == ("a1",)
    text = next(lab for lab in result.verdict.labels if lab.signal == "text.inventory")
    assert text.label == "supports"
    top = result.verdict.causes[0]
    assert top.cause == "inventory" and top.level == "Medium"  # code decided the level; text alone is capped at Medium
    assert result.llm_calls <= 10 and result.tool_calls <= 20 and not result.incomplete


@pytest.mark.parametrize(
    "case",
    ["disagree", "not_a_candidate", "invented_quote"],
)
def test_v2_keeps_nothing_that_fails_a_code_check(two_notes, case):
    cfg = v2()
    policy = {
        "disagree": honest(cfg, second=("S1", "none", "")),
        "not_a_candidate": honest(cfg, cause="ranking"),  # ranking's home stage did not fall: not gated
        "invented_quote": honest(cfg, quote="the feed was fixed this morning"),
    }[case]
    result, _ = run(two_notes, policy, cfg)
    assert not result.cited_artifacts
    assert all(lab.label != "supports" for lab in result.verdict.labels if lab.signal.startswith("text."))


def test_v2_a_finding_dated_outside_the_text_window_is_refused(tmp_path):
    context = af.ctx(tmp_path, ("a1", -200, "ops_note", af.INVENTORY_NOTE))
    try:
        cfg = from_dict({"text_queries": {"inventory": "stock inventory feed"}}, base=v2())
        result, _ = run(context, honest(cfg), cfg)
    finally:
        context.telemetry.close()
    assert not result.cited_artifacts


def test_v2_offers_text_custom_and_the_planners_own_words_reach_the_labeler(tmp_path):
    note = "Warehouse sync job crashed; storefront marks apparel lines as sold out."
    context = af.ctx(tmp_path, ("a1", -5, "ops_note", note))
    cfg = v2()
    menus, pooled = [], []

    def policy(node, payload):
        if node == "planner":
            menus.append(payload["messages"][1]["content"])
            return af.plan("text:custom", query="warehouse sold out") if len(menus) == 1 else af.plan(stop=True)
        if is_multi(payload, cfg):
            pooled.append(payload["messages"][1]["content"])
            return multi(("S1", "inventory", "storefront marks apparel lines as sold out"))
        return af.simple(node, payload)

    try:
        result, _ = run(context, policy, cfg)
    finally:
        context.telemetry.close()
    assert text_v2.CUSTOM_LINE in menus[0] and text_v2.CUSTOM_LINE not in menus[-1]
    custom = [e for e in result.evidence if e.tool == "search_evidence_text" and e.args["query"] == "warehouse sold out"]
    assert custom and custom[0].status.value == "ok"
    assert pooled and "sold out" in pooled[0] and result.cited_artifacts == ("a1",)


def test_v2_the_critics_suspect_joins_the_candidates_only_through_the_gate(two_notes):
    cfg = from_dict({"text_candidates": 1}, base=v2())
    heads = []

    def policy(node, payload):
        if node == "critic":
            return af.critic("inventory")
        if is_multi(payload, cfg):
            heads.append(payload["messages"][1]["content"].split("SNIPPETS:")[0])
            return multi()
        return af.simple(node, payload)

    run(two_notes, policy, cfg)
    assert heads and "- inventory:" in heads[0] and "- price_promo:" in heads[0]


def test_v2_with_too_few_model_calls_left_skips_the_text_step_and_never_overruns(two_notes):
    cfg = from_dict({"model_calls": 4, "reserve_calls": 2}, base=v2())
    result, llm = run(two_notes, honest(cfg), cfg)
    assert result.llm_calls <= 4 and "unknown" not in llm.nodes
    assert any(e["event"] == "skipped" for e in result.events if e["node"] == "labeler")


# ------------------------------------------------------------------------------------------------- fresh set and guards
def test_the_fresh_plan_keeps_the_first_sets_mix_and_never_overlaps_it():
    from rca.core.spec import load_spec

    spec = load_spec()
    golds = fresh.golds_b(spec, fresh.SEEDS[0])
    first = [json.loads(line) for line in (ROOT / "eval" / "gold" / "incidents.jsonl").read_text().splitlines()]
    first_held = [r for r in first if r["split"] == "heldout"]  # family counts only (public specs, no truth)

    def mix(families):
        return sorted((f, families.count(f)) for f in set(families))

    assert mix([g.family for g in golds]) == mix([r["family"] for r in first_held])
    assert all(g.id.startswith("GB-") and g.split == "heldout" for g in golds)
    assert fresh.overlap_with_first(golds) == []
    assert {g.incident.change_id for g in golds}.isdisjoint({r["incident"]["change_id"] for r in first})


def test_a_seed_that_fails_a_construction_rule_is_refused_and_recorded(monkeypatch):
    from rca.core.spec import load_spec

    def fake_truth(golds, spec, catalog, progress=print):
        return [{"id": g.id, "scenario_card": g.incident.card.model_dump()} for g in golds]

    def findings(golds, truth):
        return ["GB-01: R4 test"] if golds[0].seed // 100 == 3303 else []

    monkeypatch.setattr(fresh, "incident_findings", findings)
    seed, golds, truth, refused = fresh.build(load_spec(), Path("unused"), truth_fn=fake_truth, progress=lambda _: None)
    assert seed == 3304 and refused[0]["seed"] == 3303 and "R4" in refused[0]["reason"] and len(golds) == len(truth) == 60


def test_the_guard_reads_the_sets_tag_and_refuses_v2_on_the_spent_set(tmp_path):
    (tmp_path / "MANIFEST.json").write_text(json.dumps({"tag": guards.FRESH_TAG}))
    assert guards.freeze_tag(tmp_path) == guards.FRESH_TAG
    assert guards.freeze_tag(ROOT / "eval") == guards.FREEZE_TAG
    assert guards.config_tag("agent-v2") == "dev-final-v2" and guards.config_tag("agent") == "dev-final-v1"
    with pytest.raises(guards.HeldOutRefused, match="fresh set"):
        guards.acquire_heldout(ROOT / "eval", tmp_path / "runs", "agent-v2", config_file=None, confirmed_by="tester",
                               tag_reader=lambda tag: None)  # fmt: skip


def test_agent_v2_runs_only_a_v2_file_and_agent_only_a_v1_file():
    from rca.harness.systems import agent

    world = type("W", (), {"tool_context": lambda self, c: (_ for _ in ()).throw(AssertionError("not reached"))})()
    request = {"item_id": "GD-01", "split": "dev", "world": world, "context": object()}
    with pytest.raises(ValueError, match="own version"):
        asyncio.run(agent.run_with(request, rag=True, gateway=object(), config=load_config(V1_FILE), system="agent-v2"))
    with pytest.raises(ValueError, match="own version"):
        asyncio.run(agent.run_with(request, rag=True, gateway=object(), config=v2()))


def test_v2_accepts_a_menu_line_copied_as_an_id_and_v1_does_not(two_notes):
    calls = {"n": 0}

    def once(node, payload):
        if node == "planner":
            calls["n"] += 1
            return af.plan("segment:kpi:device: segment_breakdown (traffic_mix)") if calls["n"] == 1 else af.plan(stop=True)
        return honest(v2())(node, payload)

    lenient, _ = run(two_notes, once, v2())
    calls["n"] = 0
    strict, _ = run(two_notes, once, from_dict({"lenient_ids": False}, base=v2()))
    def ran(result) -> bool:
        return any(e.tool == "segment_breakdown" and e.args.get("dimension") == "device" for e in result.evidence)

    assert (ran(lenient), ran(strict)) == (True, False)
