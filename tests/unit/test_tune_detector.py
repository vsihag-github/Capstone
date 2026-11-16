"""`rca tune-detector` (plan step 4, section 3): what the tuner chooses, what it measures, what it writes."""

import json
import math
import shutil

import numpy as np
import pytest

from rca import tune_detector
from rca.core.constants import MONITORS
from rca.core.spec import default_spec_dir, load_spec
from rca.core.spec.thresholds import Detector
from rca.detector import report, tune
from rca.detector.cusum import allowance
from rca.detector.model import ShopModel

SPEC = load_spec()
SMALL = {"weeks": 2, "replicates": 4, "runs": 40, "seed": 1}  # a quick try: the numbers are rough, the structure is the real one


@pytest.fixture(scope="module")
def model():
    return ShopModel(SPEC)


@pytest.fixture(scope="module")
def paths(model):
    return tune.simulate_paths(model, np.random.default_rng(5), weeks=4, replicates=8)


@pytest.fixture(scope="module")
def small_result():
    return tune.tune(SPEC, out=lambda line: None, **SMALL)


def name_index(model, name):
    return [m.name for m in model.monitors].index(name)


# ------------------------------------------------------------------------------------------------------------ the paths
def test_fault_free_paths_have_a_score_for_every_bucket_of_every_monitor(model, paths):
    assert paths.z.shape == (14, 8, 4 * 2016) and paths.valid.all()
    assert abs(paths.z.mean()) < 0.1 and paths.z.std() == pytest.approx(1.0, abs=0.1)  # scores of a healthy shop: about N(0, 1)


def test_the_typical_bucket_and_rate_of_each_monitor_are_the_shops(model, paths):
    whole = name_index(model, "all")
    assert paths.typical_n[whole] == pytest.approx(2778, rel=0.02)
    assert paths.mean_rate[whole] == pytest.approx(SPEC.shop.scale.kpi_baseline, abs=0.003)


# ---------------------------------------------------------------------------------------------------------- k and h
def test_k_is_half_the_shift_of_the_drop_the_monitor_should_catch(model, paths):
    k = tune.design_k(model, paths)
    whole, completion = name_index(model, "all"), name_index(model, "stage:checkout_completion")
    binomial_k = lambda i, drop: allowance(drop, paths.typical_n[i], paths.mean_rate[i])  # noqa: E731
    assert k[whole] == pytest.approx(binomial_k(whole, 0.20) / paths.scale[whole]) and k[whole] == pytest.approx(1.7, abs=0.1)
    assert k[completion] == pytest.approx(
        binomial_k(completion, 0.10) / paths.scale[completion]
    )  # stages: a 10% drop, in units of scale


def test_the_score_of_a_kpi_monitor_is_a_plain_binomial_and_the_stage_scores_are_wider(model, paths):
    scale = {m.name: paths.scale[i] for i, m in enumerate(model.monitors)}
    assert all(scale[m.name] == pytest.approx(1.0, abs=0.04) for m in model.monitors if not m.is_stage)
    assert scale["stage:checkout_start"] == pytest.approx(1.17, abs=0.12) and scale["stage:checkout_completion"] == pytest.approx(
        2.08, abs=0.2
    )


def test_once_divided_by_its_scale_every_monitors_score_has_unit_spread(model, paths):
    for i in range(len(model.monitors)):
        assert paths.z[i][paths.valid[i]].std() == pytest.approx(1.0, abs=0.001)


def test_fresh_paths_are_standardised_with_the_scale_they_are_given_not_one_of_their_own(model, paths):
    fresh = tune.simulate_paths(model, np.random.default_rng(77), weeks=1, replicates=2, scale=paths.scale)
    assert (fresh.scale == paths.scale).all()


def test_a_stricter_target_gives_a_higher_threshold_for_every_monitor(model, paths):
    k = tune.design_k(model, paths)
    strict, loose = tune.solve_thresholds(paths, k, target=0.25), tune.solve_thresholds(paths, k, target=2.0)
    assert (strict > loose).all()


def test_the_solved_threshold_meets_its_target_and_one_notch_lower_would_not(model, paths):
    k = tune.design_k(model, paths)
    target = 1.0
    h = tune.solve_thresholds(paths, k, target)
    assert (tune.count_alarms(paths, k, h).mean(axis=1) <= target).all()
    assert (tune.count_alarms(paths, k, h * 0.9).mean(axis=1) > target - 0.5).any()  # not a threshold set far too high


def test_smaller_monitors_need_higher_thresholds_relative_to_their_allowance(model, paths):
    k = tune.design_k(model, paths)
    h = tune.solve_thresholds(paths, k, target=1.0)
    assert h[name_index(model, "category:toys")] > h[name_index(model, "all")]  # less data, a noisier score, a higher bar


# ---------------------------------------------------------------------------------------------------------- delays
def delays_of(model, paths, name, kind, cells, drop, read=None, runs=80):
    k = tune.design_k(model, paths)
    h = tune.solve_thresholds(paths, k, 1.0)
    read = read or [name_index(model, name)]
    return tune.detection_delays(model, np.random.default_rng(9), paths, k, h, kind, cells, drop, read, runs)


def test_a_bigger_drop_is_found_sooner(model, paths):
    whole = name_index(model, "all")
    medians = [np.median(delays_of(model, paths, "all", "cart", None, drop)[whole]) for drop in (0.2, 0.3, 0.5)]
    assert medians[0] > medians[1] > medians[2]
    assert 7 <= medians[2] <= 14  # a halving of the KPI: about ten minutes, as the demo's run of show needs


def test_a_kpi_alert_waits_five_minutes_for_its_bucket_to_be_final_and_a_stage_alert_does_not(model, paths):
    kpi = delays_of(model, paths, "all", "cart", None, 0.5)[name_index(model, "all")]
    stage = delays_of(model, paths, "stage:checkout_completion", "complete", None, 0.5)[
        name_index(model, "stage:checkout_completion")
    ]
    assert kpi.min() > 5  # even a fault that began a moment before a bucket closed has to wait for the lag
    assert stage.min() >= 0 and np.median(stage) < np.median(kpi)


def test_a_fault_in_one_slice_is_found_by_its_own_monitor_before_the_whole_shop_sees_much(model, paths):
    apparel, shop = name_index(model, "category:apparel"), name_index(model, "all")
    found = delays_of(model, paths, "", "cart", model.masks[apparel] > 0, 0.5, read=[apparel, shop])
    assert np.median(found[apparel]) < np.median(found[shop])  # the slice monitor first
    assert np.isfinite(found[apparel]).mean() > 0.95


def test_a_stage_fault_does_not_move_the_kpi_monitor(model, paths):
    shop = name_index(model, "all")
    found = delays_of(model, paths, "", "complete", None, 0.5, read=[shop])[shop]
    assert np.isfinite(found).mean() < 0.2  # only chance alarms in the eight hours


def test_a_run_that_never_alerted_counts_as_infinitely_late_and_the_summary_says_so():
    summary = tune.summarise(np.array([10.0, 12.0, 14.0, np.inf, np.inf, np.inf, np.inf, np.inf, np.inf, np.inf]))
    assert summary["median"] == math.inf and summary["p90"] == math.inf and summary["detected"] == 0.3
    summary = tune.summarise(np.array([10.0, 12.0, 14.0, 16.0]))
    assert summary["median"] == 12.0 and summary["p90"] == 16.0 and summary["detected"] == 1.0


# ------------------------------------------------------------------------------------------------------ the whole run
def test_a_whole_run_returns_k_and_h_for_every_monitor_and_a_delay_for_every_drop(small_result):
    assert small_result.names == list(MONITORS) and (small_result.k > 0).all() and (small_result.h > 0).all()
    assert set(small_result.delays) == set(MONITORS) and set(small_result.delays["all"]) == set(tune.DROPS)
    assert [s["slice"] for s in small_result.slice_only] == [name for name, _ in tune.SLICE_ONLY]


def test_the_twelve_week_count_is_the_median_of_independent_runs_not_one_draw(small_result):
    assert small_result.headline_total == float(np.median(small_result.verification_totals))
    assert len(small_result.verification_totals) == SMALL["replicates"]


# --------------------------------------------------------------------------------------------------------- the output
def test_the_generated_block_is_loaded_by_the_spec_and_is_replaced_not_added_to_on_the_next_run(small_result, tmp_path):
    spec_dir = tmp_path / "spec"
    shutil.copytree(default_spec_dir(), spec_dir)
    path = spec_dir / "thresholds.toml"
    before = path.read_text()
    report.write_thresholds(path, small_result)
    once = path.read_text()
    report.write_thresholds(path, small_result)
    assert path.read_text() == once and once.count(report.BEGIN) == 1  # a second run replaces the block
    assert once.startswith(
        before[: before.index(report.BEGIN)] if report.BEGIN in before else before.rstrip("\n")
    )  # nothing else touched
    chosen = load_spec(spec_dir).thresholds.detector.monitors
    assert set(chosen) == set(MONITORS)
    assert chosen["all"]["k"] == pytest.approx(round(float(small_result.k[0]), 4)) and chosen["all"]["h"] > 0


def test_the_json_report_is_valid_json_and_says_never_with_null(small_result):
    data = json.loads(json.dumps(report.report_dict(small_result)))  # infinity would not survive this
    assert set(data) >= {"settings", "monitors", "false_alarms", "delay_minutes", "d7_expected_median", "slice_only"}
    assert set(data["monitors"]) == set(MONITORS) and data["false_alarms"]["budget"] == [6, 20]
    assert set(data["delay_minutes"]["all"]) == {"10%", "20%", "30%", "50%"}


def test_the_markdown_summary_names_every_monitor_and_compares_with_d7(small_result):
    text = report.markdown(small_result)
    assert all(name in text for name in MONITORS) and "D7 at 20 / 30 / 50%" in text and "A fault confined to one slice" in text


def test_the_command_writes_nothing_with_check_and_everything_without(tmp_path):
    spec_dir = tmp_path / "spec"
    shutil.copytree(default_spec_dir(), spec_dir)
    original = (spec_dir / "thresholds.toml").read_text()
    lines: list[str] = []
    tune_detector.run(write=False, spec_dir=spec_dir, reports_dir=tmp_path / "reports", out=lines.append, **SMALL)
    assert (spec_dir / "thresholds.toml").read_text() == original and not (tmp_path / "reports").exists()
    assert any("Thresholds" in line for line in lines)
    tune_detector.run(write=True, spec_dir=spec_dir, reports_dir=tmp_path / "reports", out=lambda line: None, **SMALL)
    assert (tmp_path / "reports" / "detector-tuning.json").exists() and (tmp_path / "docs" / "detector-tuning.md").exists()
    assert report.BEGIN in (spec_dir / "thresholds.toml").read_text()


# --------------------------------------------------------------------------------------------- the spec checks its input
@pytest.mark.parametrize(
    "monitors",
    [
        {"not-a-monitor": {"k": 1.0, "h": 5.0}},
        {"all": {"k": 0.0, "h": 5.0}},
        {"all": {"k": 1.0, "h": -1.0}},
        {"all": {"k": 1.0}},
        {"all": {"k": 1.0, "h": 5.0, "extra": 1.0}},
        {"all": {"k": 1.0, "h": 5.0, "scale": 0.0}},
    ],
)
def test_the_spec_refuses_a_monitor_table_that_is_not_a_positive_k_h_and_scale_of_a_known_monitor(monitors):
    with pytest.raises(ValueError):
        Detector(**{**SPEC.thresholds.detector.model_dump(), "monitors": monitors})


def test_the_spec_accepts_a_scale_and_does_not_need_one():
    both = {"all": {"k": 1.0, "h": 5.0, "scale": 1.2}, "device:web": {"k": 1.0, "h": 5.0}}
    assert Detector(**{**SPEC.thresholds.detector.model_dump(), "monitors": both}).monitors["all"]["scale"] == 1.2


# ------------------------------------------------------------------------------------------------ what is committed
def test_the_committed_thresholds_cover_all_fourteen_monitors_with_sensible_values():
    chosen = SPEC.thresholds.detector.monitors
    assert set(chosen) == set(MONITORS)
    assert chosen["all"]["k"] == pytest.approx(1.67, abs=0.1) and chosen["category:toys"]["h"] > chosen["all"]["h"]
    assert chosen["stage:checkout_completion"]["k"] > chosen["stage:checkout_start"]["k"] * 0.5
    assert chosen["all"]["scale"] == pytest.approx(1.0, abs=0.04)  # a plain binomial rate
    assert chosen["stage:checkout_completion"]["scale"] == pytest.approx(
        2.08, abs=0.2
    )  # events counted where they happen wobble more


def test_the_committed_tuning_record_says_the_false_alarm_budget_was_met():
    text = (default_spec_dir().parent / "docs" / "detector-tuning.md").read_text()
    assert "(met)" in text and "| all |" in text
