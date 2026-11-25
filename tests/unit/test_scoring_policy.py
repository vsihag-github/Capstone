"""The scoring policy (spec/scoring_policy.toml) on incidents: rules 1-5, the switches and the hashes. Made-up fixtures."""

import importlib.util
import json
from pathlib import Path

import pytest

from rca.harness import guards, policy
from rca.harness.metrics import compute_metrics
from rca.harness.policy import ScoringPolicy
from rca.harness.schema import IncidentItem, SystemOutput, TruthRow
from rca.harness.score import score_item, score_run

ROOT = Path(__file__).resolve().parents[2]


def _item(item_id: str, family: str, rule: str) -> IncidentItem:
    return IncidentItem(item_id=item_id, split="heldout", family=family, pass_rule=rule)  # type: ignore[arg-type]


def _out(item_id: str, outcome: str = "cause_list", ranked=(), confidence=None, **extra) -> SystemOutput:
    return SystemOutput(
        item_id=item_id,
        system="S",
        outcome=outcome,
        confidence=confidence,  # type: ignore[arg-type]
        ranked=[{"cause": c, "share": s} for c, s in ranked],
        **extra,
    )


# --- the file itself ------------------------------------------------------------------------------------------------------------


def test_the_repository_policy_loads_with_the_recommended_defaults():
    loaded = policy.load()
    assert loaded.sha256 == policy.file_sha256() and len(loaded.sha256) == 64
    assert loaded.text_supported.text_supported_requires_artifact is False
    assert loaded.evidence_missing.changelog_only == ["GH-54", "GH-56", "GH-58", "GH-60"]
    assert loaded.exclusions.retrieval == ["RQ-62", "RQ-74", "RQ-78", "RQ-79", "RQ-80"]
    assert loaded.exclusions.retrieval_symptom_form == ["RQ-26", "RQ-40"]
    assert loaded.exclusions.followups == ["FU-14", "FU-24"] and loaded.exclusions.dominant_cause == ["GH-38"]
    assert loaded.refusals.context_incident == "CL-01" and loaded.refusals.scope_items == ["RF-13"]
    assert loaded.switches() == ScoringPolicy.model_validate(loaded.switches()).switches()


def test_an_unknown_key_or_bad_value_is_refused(tmp_path):
    bad = tmp_path / "p.toml"
    bad.write_text("[text_supported]\ntext_suported_requires_artifact = true\n", encoding="utf-8")
    with pytest.raises(ValueError):
        policy.load(bad)
    bad.write_text("[evidence_missing]\nchangelog_only_pass = 'anything'\n", encoding="utf-8")
    with pytest.raises(ValueError):
        policy.load(bad)


# --- rule 1: exclusions (dominant cause) and rule 4: shares ---------------------------------------------------------------------


def _compound(item_id: str, spread: float | None, same_stage: bool = False) -> TruthRow:
    return TruthRow(
        item_id=item_id,
        causes=["a", "b"],
        expected_outcome="cause_list",
        shares={"a": 0.6, "b": 0.4},
        share_spread=spread,
        same_stage=same_stage,
    )


def test_dominant_cause_exclusion_is_counted_and_only_that_metric_skips_it():
    items = [_item("GH-38", "compound", "multi_top3"), _item("GH-30", "compound", "multi_top3")]
    truth = {"GH-38": _compound("GH-38", 0.05), "GH-30": _compound("GH-30", 0.05)}
    outputs = [_out("GH-38", ranked=[("b", 0.5), ("a", 0.5)]), _out("GH-30", ranked=[("a", 0.6), ("b", 0.4)])]
    rows = score_run(items, outputs, truth)
    by_id = {row["item_id"]: row for row in rows}
    assert by_id["GH-38"]["dominant_cause_excluded"] and by_id["GH-38"]["dominant_cause_correct"] is None
    assert by_id["GH-38"]["passed"] and by_id["GH-38"]["share_abs_error"] is not None  # every other metric keeps it
    dominant = compute_metrics(rows)["policy"]["dominant_cause_correct"]
    assert dominant == {**dominant, "n": 1, "excluded": 1, "excluded_ids": ["GH-38"]} and dominant["rate"]["point"] == 1.0
    no_exclusion = ScoringPolicy(exclusions={"dominant_cause": []})
    assert (
        compute_metrics(score_run(items, outputs, truth, no_exclusion), no_exclusion)["policy"]["dominant_cause_correct"]["n"]
        == 2
    )


def test_share_tolerance_is_at_least_the_seed_spread_and_reported_beside_it():
    item = _item("GH-31", "compound", "multi_top3")
    out = _out("GH-31", ranked=[("a", 0.48), ("b", 0.52)])  # error 0.12
    wide = score_item(item, out, _compound("GH-31", 0.15))
    assert wide["share_tolerance"] == pytest.approx(0.15) and wide["share_within_tolerance"] is True
    narrow = score_item(item, out, _compound("GH-31", 0.02))
    assert narrow["share_tolerance"] == pytest.approx(0.10) and narrow["share_within_tolerance"] is False  # the floor
    off = ScoringPolicy(shares={"use_seed_spread": False, "tolerance_floor": 0.05})
    assert score_item(item, out, _compound("GH-31", 0.15), off)["share_within_tolerance"] is False
    shares = compute_metrics([wide])["policy"]["shares"]
    assert shares["per_item"] == [{"item_id": "GH-31", "share_abs_error": pytest.approx(0.12), "spread": 0.15, "tolerance": 0.15}]
    assert shares["spread_mean"]["point"] == pytest.approx(0.15)


def test_same_stage_compounds_keep_multi_top3_and_skip_only_the_share_error():
    item = _item("GH-36", "compound", "multi_top3")
    truth = _compound("GH-36", 0.05, same_stage=True)
    both = score_item(item, _out("GH-36", ranked=[("a", None), ("b", None)]), truth)
    assert both["passed"] and both["share_abs_error"] is None and both["share_within_tolerance"] is None
    assert not score_item(item, _out("GH-36", ranked=[("a", None), ("c", None)]), truth)["passed"]
    assert compute_metrics([both])["policy"]["shares"]["same_stage_not_scored"] == 1


# --- rule 2: evidence missing --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("item_id", ["GH-54", "GH-56", "GH-58", "GH-60"])
def test_changelog_only_items_pass_inconclusive_or_a_cause_below_high(item_id):
    item, truth = (
        _item(item_id, "missing", "label"),
        TruthRow(item_id=item_id, causes=["ranking"], expected_outcome="inconclusive"),
    )
    assert score_item(item, _out(item_id, "inconclusive"), truth)["pass_route"] == "inconclusive"
    medium = score_item(item, _out(item_id, ranked=[("ranking", None)], confidence="Medium"), truth)
    assert medium["passed"] and medium["pass_route"] == "cause_below_high" and not medium["passed_before_policy"]
    assert not score_item(item, _out(item_id, ranked=[("ranking", None)], confidence="High"), truth)["passed"]
    assert not score_item(item, _out(item_id, ranked=[("latency", None)], confidence="Low"), truth)["passed"]  # a wrong cause
    strict = ScoringPolicy(evidence_missing={"changelog_only": [item_id], "changelog_only_pass": "inconclusive_only"})
    assert not score_item(item, _out(item_id, ranked=[("ranking", None)], confidence="Medium"), truth, strict)["passed"]


@pytest.mark.parametrize("item_id", ["GD-20", "GH-53", "GH-55", "GH-57", "GH-59"])
def test_other_evidence_missing_items_pass_inconclusive_only(item_id):
    item, truth = (
        _item(item_id, "missing", "label"),
        TruthRow(item_id=item_id, causes=["inventory"], expected_outcome="inconclusive"),
    )
    assert score_item(item, _out(item_id, "inconclusive"), truth)["passed"]
    assert not score_item(item, _out(item_id, ranked=[("inventory", None)], confidence="Low"), truth)["passed"]


def test_the_changelog_only_items_are_their_own_row():
    rows = [
        score_item(
            _item("GH-54", "missing", "label"),
            _out("GH-54", ranked=[("ranking", None)], confidence="Low"),
            TruthRow(item_id="GH-54", causes=["ranking"], expected_outcome="inconclusive"),
        ),
        score_item(
            _item("GH-53", "missing", "label"),
            _out("GH-53", "inconclusive"),
            TruthRow(item_id="GH-53", causes=["inventory"], expected_outcome="inconclusive"),
        ),
    ]
    missing = compute_metrics(rows)["policy"]["evidence_missing"]
    assert missing["changelog_only"]["n"] == 1 and missing["changelog_only"]["passed_by_cause_below_high"] == 1
    assert (
        missing["changelog_only"]["pass_rate"]["point"] == 1.0
        and missing["changelog_only"]["pass_rate_before_policy"]["point"] == 0.0
    )
    assert missing["other"]["n"] == 1 and missing["other"]["abstention_recall"]["point"] == 1.0


# --- rule 3: text-supported (contested switch) ----------------------------------------------------------------------------------


def _text_rows(requires: bool):
    item = _item("GH-13", "single_text", "top1_is_cause")
    truth = TruthRow(item_id="GH-13", causes=["traffic_mix"], expected_outcome="cause_list", decisive_artifact_groups=["g"])
    chosen = ScoringPolicy(text_supported={"text_supported_requires_artifact": requires})
    cited = _out("GH-13", ranked=[("traffic_mix", None)], confidence="High", cited_artifacts=["t7"], decisive_artifacts=["t7"])
    uncited = _out("GH-13", ranked=[("traffic_mix", None)], confidence="High", decisive_artifacts=["t7"])
    return [score_item(item, cited, truth, chosen), score_item(item, uncited, truth, chosen)], chosen


def test_text_supported_default_is_top1_and_reports_artifact_rates_side_by_side():
    rows, chosen = _text_rows(requires=False)
    assert [r["passed"] for r in rows] == [True, True] and [r["passed_with_artifact"] for r in rows] == [True, False]
    assert not rows[1]["high_conf_wrong"] and rows[1]["high_conf_wrong_before_policy"]  # the code-as-was counted it as wrong
    text = compute_metrics(rows, chosen)["policy"]["text_supported"]
    assert text["n"] == 2 and text["pass_rate"]["point"] == 1.0 and text["artifact_cited_rate"]["point"] == 0.5
    assert text["pass_with_artifact_cited_rate"]["point"] == 0.5 and text["pass_rate_before_policy"]["point"] == 0.5


def test_text_supported_switch_flips_to_requiring_the_artifact():
    rows, chosen = _text_rows(requires=True)
    assert [r["passed"] for r in rows] == [True, False] and rows[1]["high_conf_wrong"]
    assert compute_metrics(rows, chosen)["policy"]["text_supported"]["requires_artifact"] is True


def test_the_before_after_pass_rate_is_reported():
    rows, chosen = _text_rows(requires=False)
    effect = compute_metrics(rows, chosen)["policy"]["pass_rate"]
    assert effect["after"]["point"] == 1.0 and effect["before"]["point"] == 0.5 and effect["items_changed"] == 1


# --- rule 5: abstained correctly ------------------------------------------------------------------------------------------------


def test_abstained_correctly_is_reported_beside_the_exact_outcome_pass():
    item = _item("GH-57", "missing", "label")
    truth = TruthRow(item_id="GH-57", causes=["inventory"], expected_outcome="inconclusive")
    no_drop = score_item(item, _out("GH-57", "no_confirmed_drop"), truth)
    assert not no_drop["passed"] and no_drop["abstained_correctly"] is True  # exact outcome kept for the pass rate (decision 12)
    single = score_item(
        _item("GH-01", "single_numeric", "top1_is_cause"),
        _out("GH-01", ranked=[("a", None)]),
        TruthRow(item_id="GH-01", causes=["a"], expected_outcome="cause_list"),
    )
    assert single["abstained_correctly"] is None
    block = compute_metrics([no_drop, single])["policy"]["abstained_correctly"]
    assert block["n"] == 1 and block["rate"]["point"] == 1.0 and block["exact_outcome_pass_rate"]["point"] == 0.0


def test_an_errored_world_is_not_counted_as_an_abstention():
    """A world where no system ran (no incident detected) must not raise abstention precision or recall (Opus review M1)."""
    item = _item("GH-57", "missing", "label")
    truth = TruthRow(item_id="GH-57", causes=["inventory"], expected_outcome="inconclusive")
    errored = score_item(item, _out("GH-57", "inconclusive", error="the detector raised no incident for this world"), truth)
    assert errored["errored"] and not errored["abstained"] and errored["abstained_correctly"] is False
    answered = score_item(item, _out("GH-57", "inconclusive"), truth)
    assert answered["abstained"] and answered["abstained_correctly"] is True
    metrics = compute_metrics([errored, answered])
    assert metrics["abstention_recall"]["point"] == 0.5 and metrics["abstention_precision"]["point"] == 1.0


# --- the policy hash in the frozen configs --------------------------------------------------------------------------------------


def _baseline_tool():
    spec = importlib.util.spec_from_file_location("make_baseline_config", ROOT / "tools" / "make_baseline_config.py")
    module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


def _tree(root: Path, policy_text: str) -> None:
    for name in ("thresholds.toml", "causes.toml", "incidents/checklist.toml"):
        (root / "spec" / name).parent.mkdir(parents=True, exist_ok=True)
        (root / "spec" / name).write_text(f"# {name}\n", encoding="utf-8")
    (root / "spec" / "scoring_policy.toml").write_text(policy_text, encoding="utf-8")
    (root / "eval").mkdir(exist_ok=True)
    (root / "eval" / "MANIFEST.json").write_text(json.dumps({"root_hash": "f" * 64}), encoding="utf-8")


def test_the_policy_hash_is_in_the_frozen_config_and_changes_the_config_hash(tmp_path, monkeypatch):
    tool = _baseline_tool()
    monkeypatch.setattr(tool, "ROOT", tmp_path)
    hashes = []
    for text in ("version = 1\n", "version = 1\n[text_supported]\ntext_supported_requires_artifact = true\n"):
        _tree(tmp_path, text)
        for system, prompts in (("rules", None), ("agent", tmp_path / "agent.json")):
            if prompts:
                prompts.write_text('{"mode": "full"}', encoding="utf-8")
            config = tool.build(system, prompts)
            assert config[policy.CONFIG_KEY] == policy.file_sha256(tmp_path / "spec" / "scoring_policy.toml")
            path = tmp_path / f"{system}.json"
            path.write_text(json.dumps(config), encoding="utf-8")
            hashes.append(guards.config_hash(path))
    assert len(set(hashes)) == 4  # flipping one switch changes both the baseline's and the agent's config hash


def test_a_heldout_run_refuses_a_policy_that_differs_from_the_frozen_one(tmp_path):
    current = tmp_path / "policy.toml"
    current.write_text("version = 1\n", encoding="utf-8")
    config = tmp_path / "config.json"
    config.write_text(json.dumps({policy.CONFIG_KEY: policy.file_sha256(current)}), encoding="utf-8")
    assert guards.check_policy(config, current) == policy.file_sha256(current)
    current.write_text("version = 1\n[shares]\ntolerance_floor = 0.2\n", encoding="utf-8")
    with pytest.raises(guards.HeldOutRefused, match="scoring policy changed"):
        guards.check_policy(config, current)
    config.write_text("{}", encoding="utf-8")
    with pytest.raises(guards.HeldOutRefused, match="no scoring_policy_sha256"):
        guards.check_policy(config, current)


def test_the_committed_rules_config_records_the_current_policy():
    config = json.loads((ROOT / "docs" / "review" / "configs" / "rules-frozen-v1.json").read_text(encoding="utf-8"))
    assert config[policy.CONFIG_KEY] == policy.file_sha256()
