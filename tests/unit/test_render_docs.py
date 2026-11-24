"""tools/render_docs.py: deterministic, honest about missing artifacts, and the planted artifact really appears (T41)."""

import importlib.util
import json
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
_spec = importlib.util.spec_from_file_location("render_docs", ROOT / "tools" / "render_docs.py")
render_docs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(render_docs)
Context = render_docs.Context


def scored(item: str, passed: bool, **extra) -> dict:
    row = {
        "item_id": item,
        "system": "rules",
        "family": "single_numeric",
        "pass_rule": "top1_is_cause",
        "outcome": "cause_list",
        "expected_outcome": "cause_list",
        "outcome_correct": passed,
        "passed": passed,
        "top1": passed,
        "top3_both": None,
        "artifact_cited": None,
        "share_abs_error": None,
        "share_missing": False,
        "same_stage": False,
        "abstained": False,
        "should_abstain": False,
        "confidence": "High",
        "high_conf_wrong": not passed,
        "within_budget": True,
        "steps": 4,
        "tool_calls": 7,
        "prompt_tokens": 1000,
        "completion_tokens": 200,
        "wall_seconds": 20.0,
        "errored": False,
    }
    return {**row, **extra}


@pytest.fixture
def data(tmp_path):
    """A data folder with one dev run (4 items, 3 passed), an llm_calls table (4 calls, 1 cache hit) and one metrics file."""
    folder = tmp_path / "data"
    run = folder / "eval" / "runs" / "dev" / "rules"
    run.mkdir(parents=True)
    rows = [scored(f"d{i}", i != 0) for i in range(4)]
    (run / "scored.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    with sqlite3.connect(folder / "investigator.db") as db:
        db.execute(
            """CREATE TABLE llm_calls (id INTEGER PRIMARY KEY, investigation_id TEXT, purpose TEXT, attempt INTEGER,
            estimated_prompt_tokens INTEGER, prompt_tokens INTEGER, completion_tokens INTEGER, queue_ms REAL, wire_ms REAL,
            outcome TEXT, max_tokens INTEGER, ladder TEXT, cache_hit INTEGER)"""
        )
        for i, (outcome, hit) in enumerate([("ok", 0), ("ok", 0), ("invalid_output", 0), ("ok", 1)]):
            db.execute(
                "INSERT INTO llm_calls(investigation_id, purpose, attempt, estimated_prompt_tokens, prompt_tokens,"
                " completion_tokens,"
                " queue_ms, wire_ms, outcome, max_tokens, ladder, cache_hit) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (f"inv{i % 2}", "extract", 1, 100, 1000, 100, 5.0, 4000.0, outcome, 300, None, hit),
            )
    reports = folder / "reports" / "eval"
    reports.mkdir(parents=True)
    metric = {"value": 0.875, "ci_low": 0.5, "ci_high": 1.0, "n": 8}
    (reports / "determinism.json").write_text(
        json.dumps({"system": "agent", "split": "dev", "metrics": {"identical_rate": metric}})
    )
    return folder


def render(root: Path, data: Path, text: str) -> str:
    return render_docs.render_text(text, Context(root, data))


def every_block_text() -> str:
    return "\n".join(f"<!-- AUTO:{name} -->\nSTALE-TEXT\n<!-- AUTO:end -->" for name in render_docs.REGISTRY)


def test_rendering_twice_gives_identical_text(tmp_path, data):
    text = every_block_text()
    first = render(tmp_path, data, text)
    assert first == render(tmp_path, data, first) == render(tmp_path, data, text)
    assert "STALE-TEXT" not in first


def test_a_missing_artifact_is_pending_with_the_command_and_never_a_number(tmp_path):
    empty = tmp_path / "nothing"
    for name in render_docs.REGISTRY:
        if name == "notional_cost":  # shows the assumption table first; the run part is pending
            continue
        text = render(tmp_path, empty, f"<!-- AUTO:{name} -->\nSTALE-TEXT\n<!-- AUTO:end -->")
        assert "pending:" in text, name
        assert "Produce it with" in text or "create it" in text, name
    effects = render(tmp_path, empty, "<!-- AUTO:small_model_effects -->\nSTALE-TEXT\n<!-- AUTO:end -->")
    assert effects.count("pending:") >= 14
    notional = render(tmp_path, empty, "<!-- AUTO:notional_cost -->\nSTALE-TEXT\n<!-- AUTO:end -->")
    assert "pending:" in notional


def test_a_planted_run_appears_with_its_computed_numbers(tmp_path, data):
    results = render(tmp_path, data, "<!-- AUTO:final_results -->\nSTALE-TEXT\n<!-- AUTO:end -->")
    assert "rules" in results and "0.750" in results  # 3 of 4 passed
    tokens = render(tmp_path, data, "<!-- AUTO:tokens_calls -->\nSTALE-TEXT\n<!-- AUTO:end -->")
    assert "4.00" in tokens and "7.00" in tokens and "1200" in tokens  # steps, tool calls, tokens per item
    cost = render(tmp_path, data, "<!-- AUTO:cost_per_run -->\nSTALE-TEXT\n<!-- AUTO:end -->")
    assert "| 4000 | 800 |" in cost and "Exclusive key-hours" in cost


def test_a_planted_call_table_gives_cache_rate_latency_and_throughput(tmp_path, data):
    cache = render(tmp_path, data, "<!-- AUTO:cache -->\nSTALE-TEXT\n<!-- AUTO:end -->")
    assert "| all | 4 | 1 | 0.250 |" in cache
    latency = render(tmp_path, data, "<!-- AUTO:latency -->\nSTALE-TEXT\n<!-- AUTO:end -->")
    assert "| extract | 2 | 4.00 | 4.00 |" in latency  # cache hits and the invalid call are not in the sample
    throughput = render(tmp_path, data, "<!-- AUTO:throughput -->\nSTALE-TEXT\n<!-- AUTO:end -->")
    assert "1300" in throughput and "invalid_output: 1" in throughput


def test_a_planted_metrics_file_reaches_the_compensation_table(tmp_path, data):
    effects = render(tmp_path, data, "<!-- AUTO:small_model_effects -->\nSTALE-TEXT\n<!-- AUTO:end -->")
    assert "0.875 [0.500, 1.000], n=8" in effects
    assert "1 of 4 calls were cache hits" in effects
    assert "1 of 4 calls invalid" not in effects  # F4 count is missing, so the half-measured cell stays pending


def test_notional_cost_uses_the_assumption_file_and_labels_it_a_placeholder(tmp_path, data):
    (tmp_path / "docs" / "report").mkdir(parents=True)
    (tmp_path / "docs" / "report" / "cost_assumptions.json").write_text(
        json.dumps(
            {"currency": "USD", "label": "PLACEHOLDER", "input_per_million_tokens": 2.0, "output_per_million_tokens": 10.0}
        )
    )
    text = render(tmp_path, data, "<!-- AUTO:notional_cost -->\nSTALE-TEXT\n<!-- AUTO:end -->")
    assert "PLACEHOLDER" in text and "| 0.0160 | 0.00400 |" in text  # (4,000 in x 2 + 800 out x 10) / 1e6 = 0.016


def test_unknown_blocks_and_text_outside_blocks_are_left_alone(tmp_path):
    seen = []
    text = "before\n<!-- AUTO:made_up -->\nkeep\n<!-- AUTO:end -->\nafter"
    out = render_docs.render_text(text, Context(tmp_path, tmp_path), warn=seen.append)
    assert out == text and seen and "made_up" in seen[0]


def test_check_mode_reports_a_stale_file_and_a_normal_run_fixes_it(tmp_path, capsys):
    docs = tmp_path / "docs"
    docs.mkdir()
    page = docs / "PERFORMANCE.md"
    page.write_text("# x\n<!-- AUTO:cache -->\nstale\n<!-- AUTO:end -->\n")
    args = ["--root", str(tmp_path), "--data", str(tmp_path / "data")]
    assert render_docs.main([*args, "--check"]) == 1 and "stale" in page.read_text()
    assert render_docs.main(args) == 0 and "pending:" in page.read_text()
    assert render_docs.main([*args, "--check"]) == 0


def test_the_committed_docs_only_use_known_blocks_and_are_fresh_without_artifacts(tmp_path):
    """Every marker in the documents is known to the renderer, and a render against an empty data folder changes nothing."""
    for name in render_docs.TARGETS:
        path = ROOT / name
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        for match in render_docs.BLOCK.finditer(text):
            assert match["name"] in render_docs.REGISTRY, f"{name}: {match['name']}"
        assert text.count("<!-- AUTO:end -->") == len(render_docs.BLOCK.findall(text)), f"{name}: unbalanced AUTO markers"
        assert render_docs.render_text(text, Context(ROOT, tmp_path / "empty")) == text, (
            f"{name} is stale: run tools/render_docs.py"
        )


# ---- the blocks of the 12-page report (W13) -------------------------------------------------------------------------------


def write_run(folder: Path, split: str, system: str, rows: list[dict]) -> None:
    run = folder / "eval" / "runs" / ("dev" if split == "dev" else f"heldout/{system}/heldout-run-1")
    run = run / system if split == "dev" else run
    run.mkdir(parents=True, exist_ok=True)
    (run / "scored.jsonl").write_text("".join(json.dumps({**r, "system": system}) + "\n" for r in rows), encoding="utf-8")


def outcomes(pattern: str, **extra) -> list[dict]:
    return [scored(f"d{i}", c == "1", **extra) for i, c in enumerate(pattern)]


@pytest.fixture
def four(tmp_path):
    folder = tmp_path / "four"
    for split in ("dev", "heldout"):
        write_run(folder, split, "rules", outcomes("1100" * 5))
        write_run(folder, split, "prompt", outcomes("1010" * 5))
        write_run(folder, split, "agent-no-rag", outcomes("1110" * 5))
        write_run(folder, split, "agent", outcomes("1" * 20))
    return folder


def block(tmp_path, data, name):
    return render(tmp_path, data, f"<!-- AUTO:{name} -->\nSTALE\n<!-- AUTO:end -->")


def test_the_systems_table_has_one_row_per_system_with_intervals_and_pends_the_missing(tmp_path, data, four):
    text = block(tmp_path, four, "systems_table")
    for name in ("Rule-based baseline", "Single-prompt baseline", "Agent without retrieval", "Full agent"):
        assert name in text
    assert "pending:" not in text and "1.000 [1.000, 1.000]" in text and "calibration" in text
    one = block(tmp_path, data, "systems_table")  # only the rules system exists in the small fixture
    assert "Rule-based baseline (dev, dev)" in one and one.count("pending:") == 3 and "--system prompt" in one


def test_hypotheses_apply_the_lower_bound_rule(tmp_path, four):
    text = block(tmp_path, four, "hypotheses")
    assert "supported: lower bound" in text and "is above 0" in text and "McNemar" in text
    assert "exploratory" not in text  # the held-out runs exist
    same = tmp_path / "same"
    for system in ("rules", "prompt", "agent-no-rag", "agent"):
        write_run(same, "heldout", system, outcomes("1100" * 5))
    assert "not supported: lower bound" in block(tmp_path, same, "hypotheses")  # equal systems: difference 0, bound not above 0


def test_hypotheses_fall_back_to_dev_and_say_exploratory(tmp_path):
    folder = tmp_path / "devonly"
    for system in ("rules", "prompt", "agent-no-rag", "agent"):
        write_run(folder, "dev", system, outcomes("1100" * 5))
    assert "dev run, exploratory" in block(tmp_path, folder, "hypotheses")


def test_hypotheses_name_the_missing_run(tmp_path, data):
    text = block(tmp_path, data, "hypotheses")  # one dev run of "rules": no claim can be tested
    assert "not run" in text and "pending:" in text and "heldout/agent/heldout-run-1" in text


def retrieval_file(path: Path, shape: str) -> None:
    metric = {"point": 0.5, "low": 0.4, "high": 0.6, "chance": 0.1}
    cohorts = {"all_with_cause": {"n": 70, "metrics": {k: metric for k in ("precision@5", "recall@5", "success@5", "mrr")}}}
    body = (
        {"modes": {m: {"all_generated": {"cohorts": cohorts}} for m in ("keyword", "vector", "hybrid")}}
        if shape == "modes"
        else {"cells": {"hybrid/A/none": {"cohorts": cohorts}}}
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"data_label": "synthetic", **body}))


def test_retrieval_modes_reads_the_committed_results_and_the_data_copy(tmp_path):
    root, empty = tmp_path / "repo", tmp_path / "empty"
    retrieval_file(root / "docs" / "review" / "results" / "retrieval_v2_hosted.json", "modes")
    retrieval_file(empty / "eval" / "retrieval_ablation.json", "cells")
    text = render_docs.render_text("<!-- AUTO:retrieval_modes -->\nx\n<!-- AUTO:end -->", Context(root, empty))
    assert "| keyword | 70 |" in text and "0.500 [0.400, 0.600] (chance 0.100)" in text and "hosted embeddings" in text
    both = render_docs.render_text("<!-- AUTO:retrieval_modes -->\nx\n<!-- AUTO:end -->", Context(root, empty))
    assert "hybrid/A/none" in both and both == render_docs.render_text(both, Context(root, empty))


def test_taxonomy_counts_include_f7_when_the_file_has_it(tmp_path, four):
    run = four / "eval" / "runs" / "dev" / "agent"
    (run / "taxonomy.json").write_text(json.dumps({"n_failures": 3, "primary_counts": {"F1": 1, "F7": 2, "unclassified": 0}}))
    text = block(tmp_path, four, "failure_taxonomy")
    assert "| F1 | F7 | unclassified |" in text and "| 3 | 1 | 2 | 0 |" in text
    assert "retrieval miss" in block(tmp_path, four, "failure_rollup")
