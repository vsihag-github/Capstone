"""Harness core: scorer, metrics, statistics, held-out guards, the runner and the CLI wiring (all offline, synthetic fixtures)."""

import json

import pytest

from harness_fixtures import make_config, make_eval_dir, perfect, tags
from rca import cli
from rca.core.clock import Clock
from rca.harness import guards, run, stats
from rca.harness.metrics import compare_systems, compute_metrics
from rca.harness.policy import ScoringPolicy
from rca.harness.schema import IncidentItem, SystemOutput, TruthRow, load_items, read_jsonl
from rca.harness.score import score_item, score_run


class StepClock(Clock):
    """Moves one second per reading, so wall time is known and nothing reads the system clock."""

    def __init__(self):
        from datetime import UTC, datetime, timedelta

        self.value, self.step = datetime(2026, 11, 24, tzinfo=UTC), timedelta(seconds=1)

    def now(self):
        self.value += self.step
        return self.value

    async def sleep(self, seconds):
        return None


# --- statistics -----------------------------------

def test_bootstrap_is_deterministic_and_brackets_the_mean():
    data = [1.0] * 30 + [0.0] * 30
    first, again = stats.bootstrap_mean(data), stats.bootstrap_mean(data)
    assert first == again and first.point == 0.5 and first.low < 0.5 < first.high
    assert first.low > 0.35 and first.high < 0.65  # about +/-0.13 at n = 60


def test_bootstrap_of_nothing_is_empty_not_invented():
    assert stats.bootstrap_mean([]).point is None
    assert stats.bootstrap_ratio([], []).point is None


def test_ratio_interval_for_precision():
    interval = stats.bootstrap_ratio([1, 1, 1, 0], [1, 1, 1, 1])
    assert interval.point == 0.75 and interval.low <= 0.75 <= interval.high


def test_paired_bootstrap_detects_a_clear_difference_and_a_null_one():
    better = stats.paired_bootstrap([1.0] * 40 + [0.0] * 20, [0.0] * 40 + [0.0] * 20)
    assert better.low > 0
    null = stats.paired_bootstrap([1.0, 0.0] * 30, [0.0, 1.0] * 30)
    assert null.low < 0 < null.high


def test_mcnemar_exact_matches_hand_values():
    assert stats.mcnemar_exact([True] * 8 + [False] * 2, [False] * 8 + [False] * 2)["p_value"] == pytest.approx(2 * (1 / 256))
    assert stats.mcnemar_exact([True, False], [True, False])["p_value"] == 1.0
    even = stats.mcnemar_exact([True] * 5 + [False] * 5, [False] * 5 + [True] * 5)
    assert even["discordant"] == 10 and even["p_value"] == 1.0
    with pytest.raises(ValueError):
        stats.mcnemar_exact([True], [True, False])


def test_cohen_kappa_known_values():
    assert stats.cohen_kappa([1, 1, 0, 0], [1, 1, 0, 0]) == 1.0
    assert stats.cohen_kappa([1, 1, 0, 0], [1, 0, 1, 0]) == 0.0
    assert stats.cohen_kappa([1, 1, 1], [1, 1, 1]) is None  # chance agreement 1: undefined, not 1


# --- scorer -----------------------------------

def _item(family, rule, item_id="x"):
    return IncidentItem(item_id=item_id, split="dev", family=family, pass_rule=rule)


def _out(outcome="cause_list", ranked=(), **extra):
    return SystemOutput(item_id="x", system="S", outcome=outcome, ranked=[{"cause": c, "share": s} for c, s in ranked], **extra)


def test_top1_rule_passes_only_when_the_first_cause_is_true():
    truth = TruthRow(item_id="x", causes=["inventory"], expected_outcome="cause_list")
    item = _item("single_numeric", "top1_is_cause")
    assert score_item(item, _out(ranked=[("inventory", None)]), truth)["passed"]
    assert not score_item(item, _out(ranked=[("latency", None), ("inventory", None)]), truth)["passed"]
    assert not score_item(item, _out("inconclusive"), truth)["passed"]


def test_multi_top3_needs_both_causes_and_share_error_skips_same_stage():
    truth = TruthRow(item_id="x", causes=["a", "b"], expected_outcome="cause_list", shares={"a": 0.7, "b": 0.3})
    item = _item("compound", "multi_top3")
    good = score_item(item, _out(ranked=[("a", 0.6), ("z", 0.1), ("b", 0.3)]), truth)
    assert good["passed"] and good["share_abs_error"] == pytest.approx(0.05)
    assert not score_item(item, _out(ranked=[("a", 0.6), ("z", 0.1), ("y", 0.1), ("b", 0.2)]), truth)["passed"]
    same_stage = truth.model_copy(update={"same_stage": True})
    assert score_item(item, _out(ranked=[("a", 0.6), ("b", 0.3)]), same_stage)["share_abs_error"] is None


def test_a_missing_share_counts_as_zero_and_is_flagged():
    truth = TruthRow(item_id="x", causes=["a", "b"], expected_outcome="cause_list", shares={"a": 0.5, "b": 0.5})
    row = score_item(_item("compound", "multi_top3"), _out(ranked=[("a", None), ("b", None)]), truth)
    assert row["share_abs_error"] == 0.5 and row["share_missing"]


def test_label_rule_and_text_decisive_artifact():
    truth = TruthRow(item_id="x", expected_outcome="inconclusive")
    assert score_item(_item("missing", "label"), _out("inconclusive"), truth)["passed"]
    assert not score_item(_item("missing", "label"), _out("no_confirmed_drop"), truth)["passed"]
    text = TruthRow(item_id="x", causes=["a"], expected_outcome="cause_list", decisive_artifact="t1")
    item = _item("single_text", "top1_is_cause")
    strict = ScoringPolicy(text_supported={"text_supported_requires_artifact": True})
    assert not score_item(item, _out(ranked=[("a", None)]), text, strict)["passed"]
    assert score_item(item, _out(ranked=[("a", None)], cited_artifacts=["t1"]), text, strict)["passed"]
    default_row = score_item(item, _out(ranked=[("a", None)]), text)  # the policy default: pass iff top-1 is the cause
    assert default_row["passed"] and default_row["artifact_cited"] is False and not default_row["passed_before_policy"]


def test_high_confidence_wrong_and_budget_flags():
    truth = TruthRow(item_id="x", causes=["a"], expected_outcome="cause_list")
    item = _item("single_numeric", "top1_is_cause")
    wrong = score_item(item, _out(ranked=[("b", None)], confidence="High", steps=11), truth)
    assert wrong["high_conf_wrong"] and not wrong["within_budget"]
    assert not score_item(item, _out(ranked=[("a", None)], confidence="High"), truth)["high_conf_wrong"]
    assert not score_item(item, _out(ranked=[("a", None)], cap_hit=True), truth)["within_budget"]


def test_an_item_without_output_scores_as_a_failure_not_a_gap():
    truth = {"x": TruthRow(item_id="x", causes=["a"], expected_outcome="cause_list")}
    rows = score_run([_item("single_numeric", "top1_is_cause")], [], truth)
    assert len(rows) == 1 and rows[0]["errored"] and not rows[0]["passed"]


# --- metrics -----------------------------------

def _rows(passed_flags, family="single_numeric"):
    truth = TruthRow(item_id="x", causes=["a"], expected_outcome="cause_list")
    rows = []
    for number, ok in enumerate(passed_flags):
        output = _out(ranked=[("a" if ok else "b", None)], confidence="High")
        rows.append(score_item(_item(family, "top1_is_cause", f"i{number}"), output, truth))
    return rows


def test_metrics_values_and_labels():
    metrics = compute_metrics(_rows([True, True, False, False]))
    assert metrics["pass_rate"]["point"] == 0.5 and metrics["n_items"] == 4
    assert metrics["top1_recall_single"]["point"] == 0.5
    assert metrics["calibration"]["High"]["n"] == 4 and metrics["calibration"]["Low"]["n"] == 0
    assert metrics["high_confidence_wrong_rate"]["point"] == 0.5
    assert "synthetic" in metrics["data_label"]


def test_abstention_precision_and_recall():
    truth_cause = TruthRow(item_id="x", causes=["a"], expected_outcome="cause_list")
    truth_none = TruthRow(item_id="x", expected_outcome="inconclusive")
    rows = [
        score_item(_item("outside", "label"), _out("inconclusive"), truth_none),  # true abstain
        score_item(_item("missing", "label"), _out("cause_list", ranked=[("a", None)]), truth_none),  # missed abstain
        score_item(_item("single_numeric", "top1_is_cause"), _out("inconclusive"), truth_cause),  # false abstain
        score_item(_item("single_numeric", "top1_is_cause"), _out(ranked=[("a", None)]), truth_cause),
    ]
    metrics = compute_metrics(rows)
    assert metrics["abstention_precision"]["point"] == 0.5 and metrics["abstention_recall"]["point"] == 0.5


def test_compare_systems_pairs_by_item_and_reports_mcnemar():
    better, worse = _rows([True] * 8 + [False] * 2), _rows([False] * 8 + [False] * 2)
    result = compare_systems(better, worse)
    assert result["n_pairs"] == 10 and result["difference"]["low"] > 0 and result["mcnemar"]["only_a"] == 8


# --- held-out guards -----------------------------------

@pytest.fixture
def frozen(tmp_path):
    eval_dir, digest = make_eval_dir(tmp_path / "eval")
    config = tmp_path / "config.json"
    return eval_dir, tmp_path / "runs", config, digest, make_config(config)


def _acquire(frozen, **overrides):
    eval_dir, runs, config, digest, cfg = frozen
    arguments = {"config_file": config, "confirmed_by": "reviewer", "tag_reader": tags(digest, cfg), "clock": StepClock()}
    arguments.update(overrides)
    return guards.acquire_heldout(eval_dir, runs, "rules", **arguments)


def test_heldout_is_allowed_with_matching_hashes_and_creates_a_lock(frozen):
    assert _acquire(frozen) == 1
    lock = guards.lock_path(frozen[1], "rules")
    assert lock.exists() and json.loads(lock.read_text())["confirmed_by"] == "reviewer"
    assert "heldout_start" in (lock.parent / "run.log").read_text()


def test_heldout_refuses_a_second_run_without_rerun_and_numbers_the_rerun(frozen):
    _acquire(frozen)
    with pytest.raises(guards.HeldOutRefused, match="already happened"):
        _acquire(frozen)
    assert _acquire(frozen, rerun=True) == 2
    assert guards.lock_path(frozen[1], "rules", 2).exists()
    assert _acquire(frozen, rerun=True) == 3


def test_rerun_without_a_first_run_is_refused(frozen):
    with pytest.raises(guards.HeldOutRefused, match="no first run"):
        _acquire(frozen, rerun=True)


@pytest.mark.parametrize("override,message", [
    ({"confirmed_by": None}, "human confirmation"),
    ({"confirmed_by": "  "}, "human confirmation"),
    ({"tag_reader": lambda tag: None}, "does not exist"),
    ({"config_file": None}, "needs --config"),
])
def test_heldout_refusals(frozen, override, message):
    with pytest.raises(guards.HeldOutRefused, match=message):
        _acquire(frozen, **override)
    assert not guards.lock_path(frozen[1], "rules").exists()  # a refused start leaves no lock


def test_heldout_refuses_when_the_manifest_hash_differs_from_the_tag(frozen):
    with pytest.raises(guards.HeldOutRefused, match="not the one in the tag eval-frozen-v1"):
        _acquire(frozen, tag_reader=tags("0" * 64, frozen[4]))


def test_heldout_refuses_a_tampered_gold_file(frozen):
    gold = frozen[0] / "gold/incidents.jsonl"
    gold.write_text(gold.read_text().replace("h1", "h9"), encoding="utf-8")
    with pytest.raises(guards.HeldOutRefused, match="differs from its manifest"):
        _acquire(frozen)


def test_heldout_refuses_a_tampered_manifest_root(frozen):
    path = frozen[0] / "MANIFEST.json"
    manifest = json.loads(path.read_text())
    manifest["root_hash"] = "1" * 64
    path.write_text(json.dumps(manifest))
    with pytest.raises(guards.HeldOutRefused, match="differs from its manifest"):
        _acquire(frozen, tag_reader=tags("1" * 64, frozen[4]))


def test_heldout_refuses_a_changed_config(frozen):
    make_config(frozen[2], value=2)
    with pytest.raises(guards.HeldOutRefused, match="configuration hash"):
        _acquire(frozen)


def test_heldout_refuses_without_a_manifest(tmp_path):
    with pytest.raises(guards.HeldOutRefused, match="not frozen"):
        guards.verify_manifest(tmp_path)


def test_tag_value_parsing():
    assert guards.tag_value("x\nroot_hash: " + "a" * 64, "root_hash") == "a" * 64
    assert guards.tag_value("root_hash: short", "root_hash") is None
    assert guards.tag_value(None, "config_hash") is None


# --- runner and CLI -----------------------------------

@pytest.fixture
def registered():
    run.register_system("stub-system", perfect)
    yield
    run.REGISTERED.clear()


def test_dev_run_writes_items_scores_and_metrics(frozen, registered):
    eval_dir, runs, *_ = frozen
    folder = run.evaluate_split("stub-system", "dev", eval_dir, runs, clock=StepClock())
    assert folder == runs / "dev" / "stub-system"
    rows = read_jsonl(folder / "items.jsonl")
    assert [row["item_id"] for row in rows] == ["d1", "d2", "d3"] and all(row["wall_seconds"] == 1.0 for row in rows)
    metrics = json.loads((folder / "metrics.json").read_text())
    assert metrics["n_items"] == 3 and metrics["pass_rate"]["point"] == 1.0
    assert len(read_jsonl(folder / "scored.jsonl")) == 3


def test_a_dev_run_resumes_and_does_not_rerun_finished_items(frozen, registered):
    eval_dir, runs, *_ = frozen
    calls = []
    run.register_system("stub-system", lambda item: calls.append(item["item_id"]) or perfect(item))
    run.evaluate_split("stub-system", "dev", eval_dir, runs, limit=2)
    run.evaluate_split("stub-system", "dev", eval_dir, runs)
    assert calls == ["d1", "d2", "d3"]
    assert len(read_jsonl(runs / "dev" / "stub-system" / "items.jsonl")) == 3


def test_the_system_never_sees_truth_and_a_crash_is_a_failed_item(frozen):
    eval_dir, runs, *_ = frozen
    seen = []

    def spy(item):
        seen.append(item)
        if item["item_id"] == "d2":
            raise RuntimeError("boom")
        return {"outcome": "inconclusive"}

    run.register_system("stub-system", spy)
    try:
        folder = run.evaluate_split("stub-system", "dev", eval_dir, runs)
    finally:
        run.REGISTERED.clear()
    assert all(set(item) <= {"item_id", "split", "family", "pass_rule"} for item in seen)
    rows = {row["item_id"]: row for row in read_jsonl(folder / "items.jsonl")}
    assert "RuntimeError" in rows["d2"]["error"] and rows["d2"]["completed"] is False
    assert json.loads((folder / "metrics.json").read_text())["n_errored"] == 1


def test_an_async_system_works(frozen):
    async def later(item):
        return perfect(item)

    run.register_system("stub-system", later)
    try:
        folder = run.evaluate_split("stub-system", "dev", frozen[0], frozen[1])
    finally:
        run.REGISTERED.clear()
    assert json.loads((folder / "metrics.json").read_text())["pass_rate"]["point"] == 1.0


def test_heldout_runs_once_with_hashes_and_refuses_without(frozen, registered):
    eval_dir, runs, config, digest, cfg = frozen
    with pytest.raises(guards.HeldOutRefused):
        run.evaluate_split(
            "stub-system", "heldout", eval_dir, runs, config=config, confirmed_by=None, tag_reader=tags(digest, cfg)
        )
    reader = tags(digest, cfg)
    folder = run.evaluate_split("stub-system", "heldout", eval_dir, runs, config=config, confirmed_by="me", tag_reader=reader)
    assert folder.name == "heldout-run-1" and json.loads((folder / "metrics.json").read_text())["n_items"] == 3
    with pytest.raises(guards.HeldOutRefused):
        run.evaluate_split(
            "stub-system", "heldout", eval_dir, runs, config=config, confirmed_by="me", tag_reader=tags(digest, cfg)
        )
    second = run.evaluate_split(
        "stub-system", "heldout", eval_dir, runs, config=config, confirmed_by="me", rerun=True, tag_reader=tags(digest, cfg)
    )
    assert second.name == "heldout-run-2" and folder.exists()


def test_heldout_never_takes_a_limit_and_unknown_systems_are_reported(frozen, registered, monkeypatch):
    monkeypatch.setitem(run.BUILTIN_SYSTEMS, "unbuilt", "rca.harness.systems.unbuilt:run_item")
    with pytest.raises(guards.HeldOutRefused, match="always runs in full"):
        run.evaluate_split("stub-system", "heldout", frozen[0], frozen[1], limit=1)
    with pytest.raises(run.SystemUnavailable, match="unknown system"):
        run.load_system("NOPE")
    with pytest.raises(run.SystemUnavailable, match="not built yet"):
        run.load_system("unbuilt")


def test_cli_eval_run_dev_writes_metrics_and_heldout_exits_3(frozen, registered, capsys, monkeypatch):
    monkeypatch.setitem(run.BUILTIN_SYSTEMS, "unbuilt", "rca.harness.systems.unbuilt:run_item")
    eval_dir, runs, *_ = frozen
    base = ["eval-run", "--system", "stub-system", "--eval-dir", str(eval_dir), "--runs-dir", str(runs)]
    assert cli.main([*base, "--split", "dev"]) == 0
    assert (runs / "dev" / "stub-system" / "metrics.json").is_file() and "metrics.json" in capsys.readouterr().out
    assert cli.main([*base, "--split", "heldout"]) == 3
    assert "held-out refused" in capsys.readouterr().err
    assert cli.main(["eval-run", "--system", "unbuilt", "--eval-dir", str(eval_dir), "--runs-dir", str(runs)]) == 2
    assert [item.item_id for item in load_items(eval_dir, "dev")] == ["d1", "d2", "d3"]


def test_a_baseline_uses_its_own_config_tag_and_an_agent_uses_dev_final(frozen):
    eval_dir, runs, config, digest, cfg = frozen
    assert guards.config_tag("rules") == "rules-frozen-v1" and guards.config_tag("prompt") == "prompt-frozen-v1"
    assert guards.config_tag("agent") == guards.config_tag("agent-no-rag") == "dev-final-v1"
    only_baseline = {"eval-frozen-v1": f"freeze\nroot_hash: {digest}", "rules-frozen-v1": f"x\nconfig_hash: {cfg}"}.get
    only_final = {"eval-frozen-v1": f"freeze\nroot_hash: {digest}", "dev-final-v1": f"x\nconfig_hash: {cfg}"}.get
    common = {"config_file": config, "confirmed_by": "reviewer", "clock": StepClock()}
    assert guards.acquire_heldout(eval_dir, runs, "rules", tag_reader=only_baseline, **common) == 1  # no dev-final tag needed
    with pytest.raises(guards.HeldOutRefused, match="prompt-frozen-v1"):
        guards.acquire_heldout(eval_dir, runs, "prompt", tag_reader=only_final, **common)  # a baseline needs its own tag
    with pytest.raises(guards.HeldOutRefused, match="dev-final-v1"):
        guards.acquire_heldout(eval_dir, runs, "agent", tag_reader=only_baseline, **common)  # an agent needs dev-final-v1
    assert guards.acquire_heldout(eval_dir, runs, "agent", tag_reader=only_final, **common) == 1


# --- W16a: detection per item and alert delay -------------------------------------------


def _detection_rows(records):
    truth = TruthRow(item_id="x", causes=["a"], expected_outcome="cause_list")
    rows = []
    for number, (detected, delay) in enumerate(records):
        extra = {} if detected is None else {"detected": detected, "alert_delay_minutes": delay}
        output = _out(ranked=[("a", None)], **extra)
        rows.append(score_item(_item("single_numeric", "top1_is_cause", f"i{number}"), output, truth))
    return rows


def test_the_scorer_carries_detection_from_the_runner_and_none_when_absent():
    rows = _detection_rows([(True, 12.5), (False, None), (None, None)])
    assert [(r["detected"], r["alert_delay_minutes"]) for r in rows] == [(True, 12.5), (False, None), (None, None)]


def test_detection_rate_and_alert_delay_metrics():
    rows = _detection_rows([(True, 10.0), (True, 20.0), (True, 30.0), (False, None)])
    metrics = compute_metrics(rows)
    assert metrics["detection_rate"]["point"] == 0.75 and metrics["detection_rate"]["n"] == 4
    assert metrics["alert_delay_median"] == 20.0 and metrics["alert_delay_n"] == 3
    assert metrics["alert_delay_p90"] == pytest.approx(28.0)  # numpy linear interpolation over 10, 20, 30
    assert metrics["alert_delay_minutes_mean"]["point"] == 20.0


def test_detection_metrics_are_empty_not_invented_without_detection_data():
    metrics = compute_metrics(_rows([True, False]))  # rows with no detection record at all
    assert metrics["detection_rate"]["point"] is None and metrics["alert_delay_median"] is None
    assert metrics["alert_delay_p90"] is None and metrics["alert_delay_n"] == 0


def test_detection_record_from_incident_rows():
    from datetime import datetime

    from rca.harness.worlds import detection_record

    onset = datetime(2026, 1, 2, 1, 0)
    assert detection_record([], onset) == {"detected": False, "alert_delay_minutes": None}
    rows = [{"opened_at": "2026-01-02T01:45:00"}, {"opened_at": "2026-01-02T01:20:00"}]
    assert detection_record(rows, onset) == {"detected": True, "alert_delay_minutes": 20.0}
