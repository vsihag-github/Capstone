"""T12: judge harness, human-review pack, failure taxonomy and the report renderer (offline; synthetic fixtures)."""

import asyncio
import csv
import json
import re
from pathlib import Path

import pytest
from tests.doubles.fake_llm import FakeLLM

from harness_fixtures import make_config, make_eval_dir, perfect, tags
from rca import cli
from rca.core.config import Settings
from rca.harness import judge, report, review, run, taxonomy
from rca.harness.metrics import compute_metrics
from rca.harness.schema import TruthRow, load_truth, read_jsonl, write_jsonl
from rca.llm.client import ModelClient
from rca.llm.gateway import Gateway


def make_gateway(fake):
    settings = Settings(llm_api_key="do-not-print", llm_base_url="https://example.invalid/v1")
    return Gateway(settings, client=ModelClient(settings, transport=fake.transport()), sleep=lambda _: asyncio.sleep(0))


# --- judge -------------------------------------

DOC = {
    "item_id": "h1",
    "system": "agent",
    "report": "Latency is the cause; ranking was ruled out.",
    "confidence": "Medium",
    "evidence": [{"id": "e1", "text": "p95 up"}],
    "actions": ["rollback_change"],
    "truth_cause": "SECRET-CAUSE",
}


def test_code_decides_j4_and_whether_j3_applies():
    assert judge.code_checks(DOC, {"rollback_change"})["J4"] == (True, "code")
    assert judge.code_checks({**DOC, "actions": ["delete_database"]}, {"rollback_change"})["J4"] == (False, "code")
    assert "J4" not in judge.code_checks(DOC, None) and "J4" not in judge.code_checks({"confidence": "Low"}, {"x"})
    assert "J3" not in judge.code_checks(DOC) and judge.code_checks({"confidence": "High"})["J3"] == (None, "not_applicable")
    assert "J3" not in judge.code_checks({"confidence": "High", "evidence_missing": True})


def test_rubric_order_is_stable_per_item_and_varies_across_items():
    assert judge.item_order("h1", 0) == judge.item_order("h1", 0)
    assert len({tuple(judge.item_order(f"i{n}", 0)) for n in range(30)}) > 5
    assert sorted(judge.item_order("h1", 3)) == sorted(judge.ITEMS)


def test_the_judge_prompt_shows_the_report_and_evidence_and_never_the_truth_or_the_system():
    prompt = judge.build_prompt(DOC, ["J2", "J1"])
    assert prompt.index("J2:") < prompt.index("J1:") and "p95 up" in prompt and "<untrusted>" in prompt
    assert "SECRET-CAUSE" not in prompt and "agent" not in prompt and "rollback_change" not in prompt
    assert set(judge.PROMPT_FIELDS) == {"report", "confidence", "evidence"}


@pytest.mark.parametrize(
    "entries",
    [
        [{"id": "J1", "pass": True}],  # missing items
        [{"id": "J1", "pass": True}, {"id": "J1", "pass": False}],  # duplicate
        [{"id": "J9", "pass": True}, {"id": "J1", "pass": True}],  # unknown id
        [{"id": "J1", "pass": "yes"}, {"id": "J2", "pass": True}],  # not binary
    ],
)
def test_invalid_verdicts_are_rejected(entries):
    with pytest.raises(ValueError):
        judge.parse_verdict(entries, ["J1", "J2"])


def test_a_valid_verdict_parses_case_insensitively():
    assert judge.parse_verdict([{"id": "j2", "pass": False}, {"id": "J1", "pass": True}], ["J1", "J2"]) == {
        "J1": True,
        "J2": False,
    }


def test_judge_one_merges_code_and_judge_scores_with_one_call():
    answers = [{"id": key, "pass": key != "J2"} for key in ("J1", "J2", "J3", "J5")]  # J4 is decided by code, not asked
    fake = FakeLLM(json.dumps({"items": answers}))
    result = asyncio.run(judge.judge_one(make_gateway(fake), DOC, catalog={"rollback_change"}, seed=1))
    assert len(fake.requests) == 1 and not result["invalid"]
    assert result["scores"] == {"J1": True, "J2": False, "J3": True, "J4": True, "J5": True}
    assert result["sources"]["J4"] == "code" and result["sources"]["J1"] == "judge" and "J4" not in result["order"]
    asked = fake.requests[0]["messages"][1]["content"]
    assert "J4:" not in asked and "SECRET-CAUSE" not in asked and fake.requests[0]["max_tokens"] <= 1024


def test_judge_one_marks_a_bad_model_reply_invalid_without_raising():
    result = asyncio.run(judge.judge_one(make_gateway(FakeLLM("x", "y", "z")), {**DOC, "actions": None}, catalog=None))
    assert result["invalid"] and all(value is None for value in result["scores"].values())
    assert set(result["sources"].values()) <= {"invalid", "not_applicable", "code"}


def test_the_judge_queue_is_a_deterministic_shuffle_of_everything():
    outputs = [{"item_id": f"i{n}", "system": s} for n in range(10) for s in ("agent", "prompt")]
    first = judge.queue_order(outputs, 4)
    assert first == judge.queue_order(outputs, 4) and first != outputs and len(first) == 20
    assert sorted(map(str, first)) == sorted(map(str, outputs))


def _labels(values, item="J1", rater="x"):
    return [{"item_id": f"S:i{n}", "item": item, "value": v, "rater": rater} for n, v in enumerate(values)]


def test_agreement_and_the_kappa_gate():
    human = _labels([True, True, False, False] * 5)
    same = judge.calibration_report(_labels([True, True, False, False] * 5), human, _labels([True, True, False, False] * 5))
    assert same["judge_vs_human"]["J1"]["kappa"]["point"] == 1.0 and same["judge_vs_human"]["J1"]["decision"] == "usable"
    assert same["human_vs_human"]["J1"]["raw_agreement"] == 1.0 and same["judge_vs_human"]["J2"]["n"] == 0
    random_like = judge.calibration_report(_labels([True, False, True, False] * 5), human)
    assert (
        random_like["judge_vs_human"]["J1"]["kappa"]["point"] == 0.0
        and random_like["judge_vs_human"]["J1"]["decision"] == "human-only"
    )
    assert same["judge_vs_human"]["J2"]["decision"] == "human-only"  # no labels: never "usable"
    assert same["judge_prompt_hash"] == judge.prompt_hash() and "same small model" in same["data_label"]


def test_the_prompt_hash_changes_with_the_rubric(monkeypatch):
    before = judge.prompt_hash()
    monkeypatch.setitem(judge.RUBRIC, "J2", "changed")
    assert judge.prompt_hash() != before


def test_judged_results_flatten_to_output_ids_and_skip_missing_labels():
    rows = judge.rows_from_judged([{"item_id": "h1", "system": "agent", "scores": {"J1": True, "J3": None}}])
    assert rows == [{"item_id": "agent:h1", "item": "J1", "value": True, "rater": "judge"}]


# --- a small set of runs for review, taxonomy and report -------------------------------------


def worse(item):
    answer = perfect(item)
    answer["report"] = "A short report."
    if item["item_id"] in ("h1", "d1"):
        answer.update(ranked=[{"cause": "ranking", "share": None}], confidence="High")
    if item["item_id"] == "h3":
        answer.update(outcome="cause_list", ranked=[{"cause": "latency", "share": None}])
    return answer


def explained(item):
    return {**perfect(item), "report": "A short report."}


@pytest.fixture
def runs(tmp_path):
    eval_dir, digest = make_eval_dir(tmp_path / "eval")
    config = tmp_path / "config.json"
    reader = tags(digest, make_config(config))
    runs_dir = tmp_path / "runs"
    for name, function in (("agent", explained), ("prompt", worse)):
        run.register_system(name, function)
        run.evaluate_split(name, "dev", eval_dir, runs_dir)
        run.evaluate_split(name, "heldout", eval_dir, runs_dir, config=config, confirmed_by="me", tag_reader=reader)
    yield eval_dir, runs_dir
    run.REGISTERED.clear()


# --- review pack -------------------------------------


def test_the_review_pack_is_blinded_has_an_overlap_and_lists_failures(runs, tmp_path):
    _, runs_dir = runs
    dirs = [runs_dir / "dev" / "agent", runs_dir / "dev" / "prompt", runs_dir / "heldout/prompt/heldout-run-1"]
    summary = review.write_review_pack(dirs, tmp_path / "pack", size=4, overlap=2, seed=7, failures_of="prompt")
    assert summary["pool"] == 9 and summary["rater_a"] == summary["rater_b"] == 4 and summary["unique_outputs"] == 6
    sheets = {n: list(csv.DictReader((tmp_path / "pack" / f"{n}.csv").open(encoding="utf-8"))) for n in ("rater_a", "rater_b")}
    shared = {r["review_id"] for r in sheets["rater_a"]} & {r["review_id"] for r in sheets["rater_b"]}
    assert len(shared) == 2
    text = "".join(p.read_text() for p in (tmp_path / "pack").glob("rater_*.csv"))
    assert "agent" not in text and "prompt" not in text and "expected_outcome" not in text and "truth" not in text.lower()
    key = json.loads((tmp_path / "pack/key.json").read_text())
    assert all(r["review_id"] in key for sheet in sheets.values() for r in sheet)
    failures = list(csv.DictReader((tmp_path / "pack/failures.csv").open(encoding="utf-8")))
    assert failures and all(key[r["review_id"]]["system"] == "prompt" for r in failures) and "prelabel" in failures[0]
    assert "J1: " in (tmp_path / "pack/README.txt").read_text()


def test_the_review_pack_is_deterministic_and_reports_a_shortfall(runs, tmp_path):
    _, runs_dir = runs
    dirs = [runs_dir / "dev" / "agent"]
    first = review.write_review_pack(dirs, tmp_path / "p1", size=30, overlap=10, seed=3)
    assert first["shortfall"] == 2 * 30 - 10 - 3
    review.write_review_pack(dirs, tmp_path / "p2", size=30, overlap=10, seed=3)
    assert (tmp_path / "p1/rater_a.csv").read_text() == (tmp_path / "p2/rater_a.csv").read_text()
    with pytest.raises(ValueError):
        review.write_review_pack(dirs, tmp_path / "p3", size=3, overlap=4)


def test_filled_sheets_read_back_as_labels(runs, tmp_path):
    _, runs_dir = runs
    review.write_review_pack([runs_dir / "dev" / "agent"], tmp_path / "p", size=3, overlap=1, seed=1)
    path = tmp_path / "p/rater_a.csv"
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    for row in rows:
        row.update(J1="1", J2="no", J3="", J4="Pass", J5="0", would_act="yes")
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    labels = review.read_labels(path, json.loads((tmp_path / "p/key.json").read_text()), "a")
    by_item = {label["item"]: label["value"] for label in labels}
    assert by_item == {"J1": True, "J2": False, "J3": None, "J4": True, "J5": False, "would_act": True}
    assert labels[0]["item_id"].startswith("agent:")
    assert review.parse_mark("  TRUE ") is True and review.parse_mark("maybe") is None


# --- failure taxonomy -------------------------------------


def _truth(**extra):
    return TruthRow(item_id="x", causes=["inventory"], expected_outcome="cause_list", **extra)


def _scored(**extra):
    base = {"item_id": "x", "passed": False, "should_abstain": False, "share_abs_error": None, "top1": False, "top3_both": None}
    return {**base, **extra}


def _output(**extra):
    return {
        "outcome": "cause_list",
        "ranked": [{"cause": "latency"}],
        "steps": 5,
        "completed": True,
        "cap_hit": False,
        "error": None,
        **extra,
    }


@pytest.mark.parametrize(
    "output,truth,scored,primary,labels",
    [
        (_output(cap_hit=True), _truth(), _scored(), "F6", ["F6", "F3"]),
        (_output(steps=11), _truth(), _scored(), "F6", None),
        (_output(completed=False), _truth(), _scored(), "F6", None),
        (_output(trace={"steps": [{"kind": "tool", "tool": "funnel", "args": {"a": 1}}] * 3}), _truth(), _scored(), "F6", None),
        (
            _output(outcome="inconclusive", ranked=[], error="ModelOutputInvalid: x", completed=False),
            _truth(),
            _scored(),
            "F4",
            None,
        ),
        (_output(trace={"invalid_output": True}), _truth(), _scored(), "F4", None),
        (_output(trace={"claims": [{"id": "c1", "valid": True}, {"id": "c2", "valid": False}]}), _truth(), _scored(), "F5", None),
        (
            _output(trace={"digest_dropped": ["e7"], "labeler": [{"evidence_id": "e7", "label": "neutral"}]}),
            _truth(decisive_evidence=["e7"]),
            _scored(),
            "F2c",
            ["F2c", "F2", "F3"],
        ),
        (
            _output(trace={"labeler": [{"evidence_id": "e7", "label": "contradicts"}]}),
            _truth(decisive_evidence=["e7"]),
            _scored(),
            "F2",
            None,
        ),
        (_output(trace={"tools_called": ["funnel_compare"]}), _truth(critical_tools=["latency_probe"]), _scored(), "F1", None),
        (_output(ranked=[{"cause": "latency"}, {"cause": "inventory"}]), _truth(), _scored(), "F3", ["F3"]),
        (_output(outcome="no_confirmed_drop", ranked=[]), _truth(), _scored(), "unclassified", []),
    ],
)
def test_seeded_failures_get_their_class(output, truth, scored, primary, labels):
    result = taxonomy.classify_failure(output, truth, scored)
    assert result["primary"] == primary
    if labels is not None:
        assert result["labels"] == labels


def test_a_passed_item_gets_no_label_and_unknowable_answers_and_share_errors_are_attribution_failures():
    assert taxonomy.classify_failure(_output(), _truth(), _scored(passed=True))["primary"] is None
    abstain = TruthRow(item_id="x", expected_outcome="inconclusive")
    assert taxonomy.classify_failure(_output(), abstain, _scored(should_abstain=True, top1=None))["primary"] == "F3"
    share = taxonomy.classify_failure(_output(ranked=[{"cause": "inventory"}]), _truth(), _scored(share_abs_error=0.4, top1=True))
    assert share["primary"] == "F3"
    assert (
        taxonomy.classify_failure(_output(ranked=[{"cause": "inventory"}]), _truth(), _scored(share_abs_error=0.05, top1=True))[
            "primary"
        ]
        == "unclassified"
    )


def test_classify_run_writes_counts_for_every_failure(runs):
    eval_dir, runs_dir = runs
    folder = runs_dir / "dev" / "prompt"
    summary = taxonomy.classify_run(folder, load_truth(eval_dir))
    assert summary["n_items"] == 3 and summary["n_failures"] == 1 and summary["primary_counts"]["F3"] == 1
    assert sum(summary["primary_counts"].values()) == summary["n_failures"]
    assert len(read_jsonl(folder / "taxonomy.jsonl")) == 1 and "synthetic" in summary["data_label"]


# --- report -------------------------------------


def test_the_report_is_rebuilt_from_artifacts_and_is_deterministic(runs):
    eval_dir, runs_dir = runs
    first = report.render(runs_dir, eval_dir)
    assert first == report.render(runs_dir, eval_dir)
    assert "synthetic" in first and "## Results by system" in first and "heldout-run-1" in first
    metrics = compute_metrics(read_jsonl(runs_dir / "dev/prompt/scored.jsonl"))
    assert report.interval(metrics["pass_rate"]) in first and report.interval(metrics["top1_recall_single"]) in first
    assert re.search(r"\| H1 \| Full agent beats Single-prompt baseline on top-1 recall \| 2 \|", first)  # two items paired
    assert "supported" in first and "McNemar" in first


def test_changing_an_artifact_changes_the_report(runs):
    eval_dir, runs_dir = runs
    before = report.render(runs_dir, eval_dir)
    path = runs_dir / "dev/agent/scored.jsonl"
    rows = read_jsonl(path)
    rows[0]["passed"] = False
    write_jsonl(path, rows)
    after = report.render(runs_dir, eval_dir)
    assert after != before and "yes" in after.split("## Results by system")[0]  # metrics.json now differs from the recomputation
    assert report.interval(compute_metrics(rows)["pass_rate"]) in after


def test_a_second_heldout_run_is_shown_beside_the_first(runs, tmp_path):
    eval_dir, runs_dir = runs
    config = tmp_path / "config.json"
    reader = tags(json.loads((eval_dir / "MANIFEST.json").read_text())["root_hash"], make_config(config))
    run.evaluate_split("agent", "heldout", eval_dir, runs_dir, config=config, confirmed_by="me", rerun=True, tag_reader=reader)
    text = report.render(runs_dir, eval_dir)
    assert "heldout-run-2" in text and "more than one held-out run" in text


def test_the_report_renders_optional_artifacts_when_present(runs):
    eval_dir, runs_dir = runs
    interval = {"point": 0.5, "low": 0.4, "high": 0.6, "n": 40, "chance": 0.2}
    cell = {
        "cohorts": {
            "all_with_cause": {"n": 40, "metrics": {k: interval for k in ("mrr", "success@5", "precision@5", "recall@5")}}
        },
        "cause_less": {"n": 3},
    }
    (eval_dir / "retrieval_ablation.json").write_text(
        json.dumps(
            {
                "data_label": "synthetic corpus",
                "cells": {"hybrid/A/none": cell},
                "primary": {
                    "hybrid": "hybrid/A/none",
                    "better_single": "vector/A/none",
                    "mrr": {"difference": interval, "claim": "not claimed"},
                    "success@5": {"mcnemar": {"p_value": 0.5}},
                },
            }
        )
    )
    (eval_dir / "judge_agreement.json").write_text(
        json.dumps(judge.calibration_report(_labels([True, False] * 10), _labels([True, False] * 10)))
    )
    (runs_dir / "dev/prompt/taxonomy.json").write_text(
        json.dumps(
            {"n_failures": 1, "primary_counts": {k: 0 for k in ("F1", "F2", "F2c", "F3", "F4", "F5", "F6", "unclassified")}}
        )
    )
    text = report.render(runs_dir, eval_dir)
    assert "hybrid/A/none" in text and "0.500 [0.400, 0.600] (chance 0.200)" in text and "not claimed" in text
    assert "Judge agreement" in text and "usable" in text and "Failure taxonomy" in text and "3 per cell" in text


def test_an_empty_runs_folder_says_so_instead_of_inventing_tables(tmp_path):
    text = report.render(tmp_path / "none", tmp_path)
    assert "nothing to report yet" in text and "|" not in text


def test_the_renderer_source_contains_no_typed_numbers():
    source = Path(report.__file__).read_text(encoding="utf-8")
    code = re.sub(r'""".*?"""', "", source, flags=re.DOTALL)
    literals = re.findall(r"(?<![\w.])\d+\.\d+", re.sub(r"\.\d[a-z]?\}|:\.\{[a-z]+\}", "", code))
    assert literals == [], literals


def test_cli_report_and_review_pack_commands(runs, tmp_path, capsys):
    eval_dir, runs_dir = runs
    out = tmp_path / "RESULTS.md"
    assert cli.main(["eval-report", "--runs-dir", str(runs_dir), "--eval-dir", str(eval_dir), "--out", str(out)]) == 0
    assert out.read_text().startswith("# Evaluation results")
    pack = tmp_path / "pack"
    assert (
        cli.main(["eval-review-pack", "--run", str(runs_dir / "dev/agent"), "--out", str(pack), "--size", "2", "--overlap", "1"])
        == 0
    )
    assert (pack / "rater_a.csv").is_file() and "wrote review pack" in capsys.readouterr().out


# --- F7 retrieval miss and the roll-up (W11) --------------------------------------------


def test_f7_fires_when_a_cited_or_needed_document_is_not_in_the_top_k():
    missed = _output(trace={"retrieved": ["d1", "d2"], "cited_documents": ["d9"]})
    assert taxonomy.classify_failure(missed, _truth(), _scored(top1=True))["labels"] == ["F7"]
    needed = _output(trace={"retrieved": ["d1"], "needed_documents": ["d2"]})
    assert taxonomy.classify_failure(needed, _truth(), _scored(top1=True))["primary"] == "F7"
    artifact = _output(trace={"retrieved": ["d1"]})
    assert taxonomy.classify_failure(artifact, _truth(decisive_artifact="t7"), _scored(top1=True))["primary"] == "F7"


def test_f7_stays_quiet_when_everything_was_retrieved_or_the_trace_has_no_retrieval():
    found = _output(trace={"retrieved": ["d1", "d2"], "cited_documents": ["d2"]})
    assert "F7" not in taxonomy.classify_failure(found, _truth(), _scored())["labels"]
    silent = _output(trace={"cited_documents": ["d9"]})  # no "retrieved": retrieval cannot be judged
    assert "F7" not in taxonomy.classify_failure(silent, _truth(decisive_artifact="t7"), _scored())["labels"]
    assert (
        taxonomy.classify_failure(missed := _output(trace={"retrieved": []}), _truth(), _scored(passed=True))["primary"] is None
    )
    assert missed is not None


def test_f7_ranks_after_context_lost_and_before_misread_evidence():
    assert taxonomy.PRECEDENCE.index("F2c") < taxonomy.PRECEDENCE.index("F7") < taxonomy.PRECEDENCE.index("F2")


def test_rollup_maps_the_eight_classes_to_the_templates_four():
    counts = {"F1": 1, "F2": 2, "F2c": 3, "F3": 4, "F4": 5, "F5": 6, "F6": 7, "F7": 8, "unclassified": 9}
    assert taxonomy.rollup(counts) == {
        "retrieval miss": 11,
        "reasoning error": 6,
        "tool-call error": 13,
        "hallucination": 6,
        "unclassified": 9,
    }
    assert taxonomy.rollup({}) == {
        "retrieval miss": 0,
        "reasoning error": 0,
        "tool-call error": 0,
        "hallucination": 0,
        "unclassified": 0,
    }
    assert [taxonomy.rollup_class(c) for c in ("F7", "F2c", "F3", "F6", "F5", "unclassified")] == [
        "retrieval miss",
        "retrieval miss",
        "reasoning error",
        "tool-call error",
        "hallucination",
        None,
    ]
    every = {label for _, members in taxonomy.ROLLUP for label in members}
    assert every == {"F1", "F2", "F2c", "F3", "F4", "F5", "F6", "F7"} == set(taxonomy.NAMES) - {"unclassified"}


def test_the_failure_log_tool_renders_f7_and_the_four_classes(tmp_path):
    import json
    import subprocess
    import sys

    rows = [
        {"item_id": "H-1", "system": "agent", "split": "heldout", "class": c, "summary": "s", "confirmed": True}
        for c in ("F7", "F2c", "F5")
    ]
    source = tmp_path / "failures.jsonl"
    source.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    root = Path(__file__).resolve().parents[2]
    text = subprocess.run(
        [sys.executable, str(root / "tools/render_failure_log.py"), str(source)], capture_output=True, text=True, check=True
    ).stdout
    assert "| F7 | retrieval miss" in text and "| retrieval miss | 2 |" in text and "| hallucination | 1 |" in text


def test_review_text_falls_back_to_the_trace_summary_and_empty_outputs_are_not_sampled(tmp_path):
    assert review.text_of({"report": "full", "trace": {"summary": "short"}}) == "full"
    assert review.text_of({"report": None, "trace": {"summary": "short"}}) == "short"
    assert review.text_of({"outcome": "inconclusive"}) == ""
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    rows = [
        {"system": "prompt", "item_id": "a", "outcome": "cause_list", "trace": {"summary": "s"}},
        {"system": "prompt", "item_id": "b", "outcome": "inconclusive"},
    ]
    (run_dir / "items.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    scored = [{"item_id": "a", "passed": True}, {"item_id": "b", "passed": False}]
    (run_dir / "scored.jsonl").write_text("".join(json.dumps(r) + "\n" for r in scored), encoding="utf-8")
    assert [e["item_id"] for e in review.collect_outputs([run_dir])] == ["a"]
