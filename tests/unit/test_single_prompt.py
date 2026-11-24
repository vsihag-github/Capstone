"""Single-prompt baseline offline: scripted fake model and the hand-made telemetry of `tools_fixture`; no endpoint, no gold."""

import asyncio
import json
import re
import tomllib
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path

import pytest
from tests.doubles.fake_llm import FakeLLM

from rca.cli import build_parser
from rca.core.config import Settings
from rca.harness import guards, run
from rca.harness.schema import IncidentItem, SystemOutput, read_jsonl
from rca.harness.systems import rules
from rca.harness.systems import single_prompt as sp
from rca.harness.systems import single_prompt_prompts as prompts
from rca.harness.worlds import REQUEST_KEYS, Opened
from rca.llm.client import ModelClient
from rca.llm.gateway import CallLog, Gateway
from rca.safety.render import failure_log_markdown, load_jsonl
from rca.tools.base import IncidentContext
from tools_fixture import FAULT_START, build, context

ROOT = Path(__file__).resolve().parents[2]
AS_OF = FAULT_START + timedelta(minutes=40)


class WorldStub:
    """What `WorldHandle` offers a system: a fresh read-only tool context for the incident context it is given."""

    def __init__(self, folder: Path):
        self.folder = folder

    def tool_context(self, incident):
        return context(self.folder, as_of=AS_OF)


class Spy(dict):
    """A request that records every key a system reads."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.read: set[str] = set()

    def __getitem__(self, key):
        self.read.add(key)
        return super().__getitem__(key)

    def get(self, key, default=None):
        self.read.add(key)
        return super().get(key, default)


def make_request(tmp_path, item_id="D-01") -> Spy:
    incident = IncidentContext(onset=FAULT_START, trigger_bucket=FAULT_START, slices=("category:apparel",), started=FAULT_START)
    return Spy(item_id=item_id, split="dev", world=WorldStub(build(tmp_path / "world")), context=incident)


def gateway_for(fake: FakeLLM, tmp_path) -> Gateway:
    settings = Settings(llm_api_key="do-not-print", llm_base_url="https://example.invalid/v1")
    return Gateway(
        settings, client=ModelClient(settings, transport=fake.transport()), log=CallLog(tmp_path / "gw.db"),
        sleep=lambda _: asyncio.sleep(0),
    )  # fmt: skip


def answer(outcome="cause_list", causes=(("ranking", "High", ("E2",)),), **more) -> str:
    return json.dumps(
        {
            "outcome": outcome,
            "summary": "ok",
            "causes": [{"cause": c, "confidence": k, "evidence": list(e)} for c, k, e in causes],
        }
        | more
    )


def assessments(supported=("ranking",)) -> str:
    names = ["ranking", "inventory", "traffic_mix", "price_promo", "latency", "delivery_fee", "payment_failure"]
    rows = [
        {"cause": n, "verdict": "supported" if n in supported else "no_data", "evidence": ["E2"] if n in supported else []}
        for n in names
    ]
    return json.dumps({"assessments": rows})


def start(fake: FakeLLM, tmp_path, strategy="a", **knobs) -> sp.Runtime:
    config = prompts.PromptConfig(strategy=strategy, **knobs)
    return sp.configure(config, gateway=gateway_for(fake, tmp_path), out_dir=tmp_path / "run")


def kinds(runtime: sp.Runtime) -> dict:
    return dict(runtime.failures.counts)


def run_one(tmp_path, fake, strategy="a", **knobs):
    runtime = start(fake, tmp_path, strategy, **knobs)
    request = make_request(tmp_path)
    return runtime, request, asyncio.run(sp.run_item(request))


# ------------------------------------------------------------------------------------------------ each strategy answers
def test_strategy_a_makes_one_call_and_returns_a_valid_system_output(tmp_path):
    fake = FakeLLM(answer())
    runtime, request, out = run_one(tmp_path, fake)
    row = SystemOutput.model_validate({**out, "item_id": "D-01", "system": "prompt"})
    assert row.outcome == "cause_list" and [r.cause for r in row.ranked] == ["ranking"] and row.confidence == "High"
    assert len(fake.requests) == 1 and row.steps == 1 and row.tool_calls == 14
    assert out["trace"]["model_stated"] and out["trace"]["strategy"] == "a" and out["trace"]["cited_evidence"] == ["E2"]
    assert row.prompt_tokens == 10 and row.completion_tokens == 5  # read back from the call log
    assert kinds(runtime) == {}


def test_strategy_b_stops_after_two_agreeing_samples_and_shows_each_sample_another_order(tmp_path):
    fake = FakeLLM(answer(reasoning="r"), answer(reasoning="r"), answer(reasoning="never asked"))
    runtime, _, out = run_one(tmp_path, fake, "b")
    assert len(fake.requests) == 2 and out["steps"] == 2 and out["outcome"] == "cause_list"
    users = [r["messages"][1]["content"] for r in fake.requests]
    assert users[0] != users[1] and sorted(users[0].splitlines()) == sorted(users[1].splitlines())  # same lines, other order


def test_strategy_b_takes_the_majority_of_three_and_never_exceeds_four_calls(tmp_path):
    inventory = answer(causes=(("inventory", "Medium", ("E2",)),))
    fake = FakeLLM(inventory, answer(), answer())
    _, _, out = run_one(tmp_path, fake, "b")
    assert len(fake.requests) == 3 and out["ranked"][0]["cause"] == "ranking" and out["trace"]["votes"] == [2, 1]


def test_strategy_c_assesses_every_cause_then_decides(tmp_path):
    fake = FakeLLM(assessments(), answer())
    _, _, out = run_one(tmp_path, fake, "c")
    assert len(fake.requests) == 2 and out["trace"]["assessments"]["ranking"] == "supported" and out["steps"] == 2
    assert "ranking: supported (E2)" in fake.requests[1]["messages"][1]["content"]
    assert "Step 1 of 2" in fake.requests[0]["messages"][0]["content"]


def test_a_non_cause_outcome_has_no_ranked_causes(tmp_path):
    _, _, out = run_one(tmp_path, FakeLLM(answer("inconclusive", causes=())))
    assert out["outcome"] == "inconclusive" and out["ranked"] == [] and out["confidence"] is None


def test_shares_come_from_the_attribution_code_not_from_the_model(tmp_path):
    two = answer(causes=(("ranking", "High", ("E2",)), ("inventory", "Medium", ("E2",))))
    _, _, out = run_one(tmp_path, FakeLLM(two))
    assert [r["cause"] for r in out["ranked"]] == ["ranking", "inventory"]
    assert all("share" in r for r in out["ranked"]) and out["trace"]["attribution_status"] is not None


# ------------------------------------------------------------------------------------------------ how a small model breaks
def test_text_around_the_json_is_repaired_once_and_counted(tmp_path):
    fake = FakeLLM("Here is my answer:\n" + answer() + "\nHope this helps.")
    runtime, _, out = run_one(tmp_path, fake)
    assert out["outcome"] == "cause_list" and len(fake.requests) == 1 and kinds(runtime) == {"extra_prose": 1}


def test_invalid_json_is_re_asked_and_counted(tmp_path):
    fake = FakeLLM("I think the ranker.", answer())
    runtime, _, out = run_one(tmp_path, fake)
    assert out["outcome"] == "cause_list" and len(fake.requests) == 2 and kinds(runtime) == {"invalid_json": 1}
    assert "Previous reply" in fake.requests[1]["messages"][1]["content"]


def test_wrong_keys_unknown_cause_and_unknown_outcome_are_rejected_and_counted(tmp_path):
    bad_keys = json.dumps({"verdict": "ranking"})
    bad_cause = answer(causes=(("search_ranking", "High", ("E2",)),))
    bad_outcome = answer("resolved", causes=())
    runtime, _, out = run_one(tmp_path, FakeLLM(bad_keys, bad_cause, bad_outcome, answer()), max_calls=0, strategy="a")
    assert out["completed"] is False and out["outcome"] == "inconclusive"  # a has 3 attempts; the 4th reply is never asked
    assert kinds(runtime) == {"wrong_keys": 1, "unknown_cause": 1, "unknown_outcome": 1, "no_valid_answer": 1}


def test_an_invented_evidence_id_is_rejected_and_the_retry_is_told_the_legal_ids(tmp_path):
    fake = FakeLLM(answer(causes=(("ranking", "High", ("E99",)),)), answer())
    runtime, _, out = run_one(tmp_path, fake)
    assert out["outcome"] == "cause_list" and kinds(runtime) == {"invented_evidence_id": 1}
    assert "E99" in fake.requests[1]["messages"][1]["content"] and "E1 to E" in fake.requests[1]["messages"][1]["content"]


def test_a_cause_with_no_evidence_is_rejected(tmp_path):
    runtime, _, _ = run_one(tmp_path, FakeLLM(answer(causes=(("ranking", "High", ()),)), answer()))
    assert kinds(runtime) == {"uncited_cause": 1}


def test_the_call_limit_is_never_exceeded_whatever_the_strategy(tmp_path):
    for strategy in "abc":
        junk = ["not json"] * 8
        fake = FakeLLM(*junk)
        _, _, out = run_one(tmp_path / strategy, fake, strategy)
        assert len(fake.requests) <= prompts.HARD_CALL_CAP and out["steps"] <= prompts.HARD_CALL_CAP
        assert out["completed"] is False and out["outcome"] == "inconclusive"


def test_a_cut_off_reply_is_counted_as_unseen(tmp_path):
    fake = FakeLLM({"text": '{"outcome": "cause_', "finish_reason": "length"}, answer())
    runtime, _, out = run_one(tmp_path, fake)
    assert out["outcome"] == "cause_list" and kinds(runtime) == {"truncated_or_unseen": 1}


def test_examples_are_dropped_to_fit_the_prompt_limit_and_a_prompt_that_cannot_fit_makes_no_call(tmp_path):
    config = prompts.PromptConfig()
    spec_text = sp.system_text(config, __import__("rca.core.spec", fromlist=["load_spec"]).load_spec(), "a")
    from rca.llm.tokens import request_tokens

    header, lines = "Re-test: confirmed.", ["E1 change_log ok | x"] * 14
    bare = request_tokens(spec_text, sp.user_text(config, [], header, lines))
    full = request_tokens(spec_text, sp.user_text(config, list(config.few_shot), header, lines))
    assert full > bare
    fake = FakeLLM(answer())
    runtime, _, out = run_one(tmp_path / "t", fake, max_prompt_tokens=max(1000, full - 1))
    assert out["outcome"] == "cause_list" and kinds(runtime).get("context_trimmed") == 1
    runtime, _, out = run_one(tmp_path / "o", FakeLLM(), max_prompt_tokens=1000)
    assert out["completed"] is False and kinds(runtime) == {"context_overflow": 1} and out["steps"] == 0


def test_every_failure_row_renders_in_the_failure_log_table(tmp_path):
    runtime, _, _ = run_one(tmp_path, FakeLLM("prose only", answer(causes=(("ranking", "High", ("E99",)),)), answer()))
    rows = load_jsonl(tmp_path / "run" / "failures.jsonl")
    assert {r["kind"] for r in rows} == {"invalid_json", "invented_evidence_id"} and {r["class"] for r in rows} == {"F4", "F5"}
    table = failure_log_markdown(rows)
    assert "| F4 | invalid output | 1 |" in table and "| F5 | unsupported claim | 1 |" in table
    runtime.failures.write_counts()
    counts = json.loads((tmp_path / "run" / "failure_counts.json").read_text())
    assert counts["by_kind"] == {"invalid_json": 1, "invented_evidence_id": 1} and counts["by_class"] == {"F4": 1, "F5": 1}


# ------------------------------------------------------------------------------------------------ the boundary
def test_the_system_reads_only_the_four_request_keys(tmp_path):
    fake = FakeLLM(answer())
    _, request, _ = run_one(tmp_path, fake)
    assert request.read <= set(REQUEST_KEYS) and {"world", "context", "item_id", "split"} <= request.read
    prompt = json.dumps(fake.requests[0]["messages"])
    assert "truth" not in prompt.lower().replace("true", "") and "gold" not in prompt.lower()


def test_modules_name_no_eval_folder_no_truth_and_no_clock():
    for name in ("single_prompt", "single_prompt_prompts", "single_prompt_failures"):
        text = (ROOT / "src/rca/harness/systems" / f"{name}.py").read_text()
        assert not re.search(r"rca\.truth|eval/(gold|truth)|\.env\b|datetime\.now|time\.time\(|utcnow", text), name
        assert len(text.splitlines()) < 600


def test_a_system_without_a_context_is_answered_inconclusive(tmp_path):
    start(FakeLLM(), tmp_path)
    out = asyncio.run(sp.run_item({"item_id": "D-01", "split": "dev", "world": None, "context": None}))
    assert out["outcome"] == "inconclusive" and out["completed"] is False


# ------------------------------------------------------------------------------------------------ the hashable config
def test_the_config_hash_equals_the_guard_hash_of_its_file_and_changes_with_any_text(tmp_path):
    config = prompts.PromptConfig(strategy="b")
    path = tmp_path / "cfg.json"
    path.write_text(json.dumps(config.to_dict(), indent=2, sort_keys=True))
    assert guards.config_hash(path) == config.sha256() == prompts.load_config(path).sha256()
    edited = prompts.from_dict({"prompts": {"rules": "changed"}, "strategy": "b"})
    assert edited.sha256() != config.sha256() and edited.prompts["system"] == config.prompts["system"]


def test_the_frozen_file_of_make_baseline_config_is_read_and_unknown_keys_are_refused(tmp_path):
    inner = prompts.PromptConfig(strategy="c").to_dict()
    frozen = {"system": "prompt", "gold_root_hash": "0" * 64, "prompts_sha256": "1" * 64, "prompts": inner}
    path = tmp_path / "prompt-frozen-v1.json"
    path.write_text(json.dumps(frozen))
    assert (
        prompts.load_config(path).strategy == "c"
        and prompts.load_config(path).sha256() == prompts.PromptConfig(strategy="c").sha256()
    )
    with pytest.raises(ValueError, match="unknown config keys"):
        prompts.from_dict({"temperature": 0.7})
    for bad in ({"strategy": "d"}, {"samples": 4}, {"max_calls": 5}, {"few_shot": ["CL-99"]}, {"max_tokens": 2000}):
        with pytest.raises(ValueError):
            prompts.from_dict(bad)


def test_few_shot_examples_come_from_the_scripted_incidents_only():
    scripted = {row["id"] for row in tomllib.loads((ROOT / "spec/incidents/checklist.toml").read_text())["incident"]}
    assert len(scripted) == 13 and set(prompts.EXAMPLES) <= scripted and set(prompts.DEFAULT_FEW_SHOT) <= set(prompts.EXAMPLES)
    for name, example in prompts.EXAMPLES.items():
        assert not re.search(r"\b[DH]-\d", json.dumps(example)), name  # no gold item id
        for line in example["evidence"]:
            assert re.match(r"E\d+ \w+ (ok|no_data)", line), line
        assert {i for c in example["answer"]["causes"] for i in c["evidence"]} <= {
            line.split()[0] for line in example["evidence"]
        }


# ------------------------------------------------------------------------------------------------ the harness and the CLI
def test_the_cli_takes_strategy_and_prompt_config_and_the_registry_names_the_system():
    args = build_parser().parse_args(["eval-run", "--system", "prompt", "--strategy", "b", "--prompt-config", "x.json"])
    assert args.strategy == "b" and args.prompt_config == "x.json"
    assert run.BUILTIN_SYSTEMS["prompt"] == "rca.harness.systems.single_prompt:run_item"
    assert run.load_system("prompt") is sp.run_item and sp.run_item.needs_world is True


def test_held_out_uses_only_the_frozen_file_and_refuses_a_different_strategy_or_prompt_file(tmp_path):
    frozen = tmp_path / "frozen.json"
    frozen.write_text(json.dumps({"system": "prompt", "prompts": prompts.PromptConfig(strategy="b").to_dict()}))
    assert run._prompt_settings(sp.run_item, "heldout", frozen, None, None).strategy == "b"
    assert run._prompt_settings(sp.run_item, "heldout", frozen, "b", None).strategy == "b"
    with pytest.raises(guards.HeldOutRefused):
        run._prompt_settings(sp.run_item, "heldout", frozen, "a", None)
    with pytest.raises(guards.HeldOutRefused):
        run._prompt_settings(sp.run_item, "heldout", frozen, None, tmp_path / "other.json")
    assert run._prompt_settings(sp.run_item, "dev", None, "c", None).strategy == "c"
    assert run._prompt_settings(rules.run_item, "dev", None, None, None) is None
    with pytest.raises(ValueError):
        run._prompt_settings(rules.run_item, "dev", None, "a", None)


def test_the_runner_writes_the_item_row_the_failure_log_and_the_strategy_folder(tmp_path):
    fake = FakeLLM("garbled", answer())
    start(fake, tmp_path, "a")
    request = make_request(tmp_path)

    class Provider:
        @contextmanager
        def open(self, item):
            yield Opened(dict(request), {})

    item = IncidentItem(item_id="D-01", split="dev", family="single_numeric", pass_rule="top1_is_cause")
    out_dir = tmp_path / "run"
    outputs = run.run_items([item], sp.run_item, "prompt", out_dir, provider=Provider())
    assert outputs[0].completed and outputs[0].ranked[0].cause == "ranking"
    assert read_jsonl(out_dir / "items.jsonl")[0]["trace"]["failures"] == {"invalid_json": 1}
    assert len(read_jsonl(out_dir / "failures.jsonl")) == 1


def test_collect_prompting_turns_strategy_run_folders_into_the_table_input(tmp_path):
    import importlib.util

    spec = importlib.util.spec_from_file_location("collect_prompting", ROOT / "tools/collect_prompting.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    folder = tmp_path / "dev" / "prompt-b"
    folder.mkdir(parents=True)
    interval = {"point": 0.5, "low": 0.3, "high": 0.7, "n": 20}
    (folder / "metrics.json").write_text(json.dumps({"n_items": 20, "pass_rate": interval, "outcome_accuracy": interval}))
    (folder / "items.jsonl").write_text(json.dumps({"steps": 2, "prompt_tokens": 100, "completion_tokens": 20}) + "\n")
    (folder / "failure_counts.json").write_text(json.dumps({"by_kind": {"invalid_json": 3}}))
    data = tool.collect(tmp_path)
    assert [s["name"][0] for s in data["strategies"]] == ["b"] and data["strategies"][0]["calls"] == 2
    assert data["strategies"][0]["metrics"]["pass_rate"]["value"] == 0.5
    assert data["strategies"][0]["metrics"]["invalid_output_events"]["value"] == 3.0
    from rca.safety.render import prompting_table_markdown

    assert "b: chain of thought" in prompting_table_markdown(data)
