"""Calibration (plan step 3, section 6): each scripted incident lands at its target, and each cause leaves its own footprint.

These run the full catalog, so they are the slowest tests of step 3 (about two minutes in all). The footprints are the thresholds
the specification itself gives each cause's signals in spec/causes.toml (for example "click share down at least 10% and
add-to-cart per click within 8%"), so a footprint test cannot drift from what the investigator will look for.
"""

import shutil
from datetime import timedelta

import pytest

from harness import pooled_z
from rca import calibrate
from rca.calibration.measure import Lab, drops, faulty_slice, rates, sums
from rca.core.spec import default_spec_dir, load_spec
from rca.telemetry.schema import minute_key

SPEC = load_spec()
INCIDENTS = {i.id: i for i in SPEC.checklist.incident}
FLAT = 0.08  # "within 8%": the specification's meaning of "did not move"
DROP = 0.10  # "down at least 10%": the specification's meaning of "moved"
CELL_Z = 4.0  # a cell's rate may differ from the control's by chance; this many pooled standard errors is no longer chance


@pytest.fixture(scope="module")
def lab(real_catalog_path):
    return Lab(SPEC, real_catalog_path)


@pytest.fixture(scope="module")
def control(lab):
    return lab.simulate()


@pytest.fixture(scope="module")
def measured(lab, control):
    return {label: lab.measure(incident, control) for label, incident in INCIDENTS.items()}


def drop_where(lab, control, label, where, measure, from_minutes=None, to_minutes=None):
    """The drop of one funnel measure over the cells where `where` holds. The window is the incident's own unless `from_minutes`
    and `to_minutes` (after the onset) say otherwise."""
    incident = INCIDENTS[label]
    sink, start = lab.simulate(incident)
    first, last = lab.window(incident, start)
    if from_minutes is not None:
        onset = start + timedelta(hours=lab.fault_hour)
        first, last = minute_key(onset + timedelta(minutes=from_minutes)), minute_key(onset + timedelta(minutes=to_minutes))
    return drops(sums(control[0], first, last, where), sums(sink, first, last, where))[measure]


# ----------------------------------------------------------------------------------------------------------------- baseline
def test_the_healthy_shop_hits_the_specified_rates_over_a_simulated_day(real_catalog_path):
    sink, _ = Lab(SPEC, real_catalog_path, volume_scale=1.0, hours=24).simulate()
    got, scale = rates(sums(sink, "0", "9")), SPEC.shop.scale
    assert got["click_share"] == pytest.approx(scale.click_share, abs=0.005)
    assert got["cart_per_click"] == pytest.approx(scale.cart_per_click, abs=0.005)
    assert got["kpi"] == pytest.approx(scale.click_share * scale.cart_per_click, abs=0.002)
    assert got["checkout_start"] == pytest.approx(scale.checkout_start_share, abs=calibrate.START_TOLERANCE)


# ----------------------------------------------------------------------------------------------------------------- targets
@pytest.mark.parametrize("label", [label for label in INCIDENTS if label != "CL-09"])
def test_each_incident_lands_within_three_points_of_its_target(measured, label):
    row = calibrate.incident_row(INCIDENTS[label], measured[label])
    assert row.ok, f"{label}: the target is {row.target} and the measure came to {row.measured} (basis {row.basis})"


def test_the_two_headline_incidents_reach_about_half(measured):
    assert measured["CL-01"].kpi_drop == pytest.approx(0.50, abs=0.03)
    assert measured["CL-05"].kpi_drop == pytest.approx(0.50, abs=0.03)


@pytest.mark.xfail(
    strict=True,
    reason="OPEN DECISION (docs/PROGRESS.md): CL-09 targets a 30% KPI drop overall from two categories (35% of sessions),"
    " which needs about 99% of their items unavailable. Change the target, the slice or the knob, then remove this mark.",
)
def test_cl09_lands_within_three_points_of_its_target(measured):
    assert calibrate.incident_row(INCIDENTS["CL-09"], measured["CL-09"]).ok


# --------------------------------------------------------------------------------------------------------------- footprints
def test_ranking_moves_clicks_and_leaves_carts_per_click_alone(measured):
    for label in ("CL-01", "CL-11"):
        m = measured[label]
        assert m.overall["click_share"] >= DROP, label
        assert abs(m.overall["cart_per_click"]) <= FLAT, label


def test_inventory_moves_carts_per_click_in_its_slice_and_leaves_clicks_alone(measured):
    m = measured["CL-02"]
    assert m.inside["cart_per_click"] >= DROP
    assert abs(m.inside["click_share"]) <= FLAT and abs(m.overall["click_share"]) <= FLAT


def test_a_price_rise_moves_carts_per_click_in_its_slice_and_leaves_clicks_alone(measured):
    m = measured["CL-04"]
    assert m.inside["cart_per_click"] >= DROP
    assert abs(m.inside["click_share"]) <= FLAT


def test_slow_search_moves_clicks_everywhere_and_the_response_time_shows_it(measured):
    for label in ("CL-05", "CL-10"):
        assert measured[label].p95_ratio >= 1.5, label  # the latency signal: p95 at least 1.5 times the baseline
    assert measured["CL-05"].overall["click_share"] >= DROP


def test_a_dearer_delivery_moves_checkout_starts_and_nothing_above_it(measured):
    m = measured["CL-13"]
    assert m.overall["checkout_start"] >= DROP
    assert abs(m.overall["click_share"]) <= FLAT and abs(m.overall["cart_per_click"]) <= FLAT


def test_a_failing_payment_route_moves_completion_and_nothing_above_it(measured):
    m = measured["CL-12"]
    assert m.overall["checkout_completion"] >= DROP
    for name in ("click_share", "cart_per_click", "checkout_start"):
        assert abs(m.overall[name]) <= FLAT, name


def test_an_ios_cart_break_moves_carts_only_on_ios(lab, control, measured):
    assert measured["CL-08"].inside["cart_per_click"] >= 0.5
    assert abs(measured["CL-08"].overall["click_share"]) <= FLAT
    others = lambda cell: cell[2] != "ios"  # noqa: E731
    assert abs(drop_where(lab, control, "CL-08", others, "cart_per_click")) <= 0.02  # the other devices are untouched


def test_a_traffic_campaign_changes_who_arrives_not_how_each_kind_of_shopper_behaves(lab, control, measured):
    assert measured["CL-03"].overall["kpi"] >= DROP  # the shop's KPI falls ...
    sink, start = lab.simulate(INCIDENTS["CL-03"])
    first, last = lab.window(INCIDENTS["CL-03"], start)
    checked = 0
    for cell in {cell for (_, cell) in sink.minutes}:
        before = sums(control[0], first, last, lambda c, cell=cell: c == cell)
        after = sums(sink, first, last, lambda c, cell=cell: c == cell)
        if min(before["sess_started"], after["sess_started"]) >= 1000:  # a cell big enough to have a rate
            z = pooled_z(after["sess_atc"], after["sess_started"], before["sess_atc"], before["sess_started"])
            assert z < CELL_Z, f"{cell}: its KPI moved by {z:.1f} standard errors"  # ... but each cell converts as before
            checked += 1
    assert checked >= 20  # most of the 45 cells were big enough to test


def test_a_transient_fault_is_gone_when_it_recovers(lab, control, measured):
    assert measured["CL-10"].kpi_drop == pytest.approx(0.30, abs=0.03)  # while it lasts (the window is its ten minutes)
    after = drop_where(lab, control, "CL-10", lambda cell: True, "kpi", from_minutes=20, to_minutes=60)
    assert abs(after) <= 0.02  # from twenty minutes on, back to normal


def test_two_causes_leave_two_footprints(lab, control, measured):
    home = lambda cell: cell[1] == "home"  # noqa: E731
    apparel = lambda cell: cell[1] == "apparel"  # noqa: E731
    assert measured["CL-06"].overall["click_share"] >= 0.2 and drop_where(lab, control, "CL-06", home, "cart_per_click") >= DROP
    assert (
        measured["CL-07"].overall["click_share"] >= DROP and drop_where(lab, control, "CL-07", apparel, "cart_per_click") >= DROP
    )
    assert measured["CL-07"].p95_ratio >= 1.5


def hardest_hit_stage(drops_by_measure):
    """The funnel measure that fell most (the home stage of the fault, as the investigator will see it)."""
    stages = ("click_share", "cart_per_click", "checkout_start", "checkout_completion")
    return max(stages, key=lambda stage: drops_by_measure[stage])


def test_each_single_cause_bites_at_a_different_stage(measured):
    """Ranking, inventory, delivery and payment each hurt a different stage, in the population the cause acts on."""
    assert hardest_hit_stage(measured["CL-01"].overall) == "click_share"
    assert hardest_hit_stage(measured["CL-02"].inside) == "cart_per_click"
    assert hardest_hit_stage(measured["CL-13"].overall) == "checkout_start"
    assert hardest_hit_stage(measured["CL-12"].overall) == "checkout_completion"


def test_the_slice_of_each_incident_is_what_its_faults_say(measured):
    inside = faulty_slice(INCIDENTS["CL-02"])
    assert inside(("head", "apparel", "ios")) and not inside(("head", "home", "ios"))
    assert faulty_slice(INCIDENTS["CL-01"])(("tail", "toys", "web"))  # an empty slice is the whole shop


# ------------------------------------------------------------------------------------------------------ the command itself
@pytest.fixture(scope="module")
def command_run(tmp_path_factory, real_catalog_path):
    folder = tmp_path_factory.mktemp("calibrate")
    shutil.copytree(default_spec_dir(), folder / "spec")
    lines: list[str] = []
    code = calibrate.run(real_catalog_path, write=True, spec_dir=folder / "spec", out=lines.append)
    return folder, code, lines


def test_the_command_reports_every_miss_and_says_so_in_its_exit_code(command_run):
    _, code, lines = command_run
    text = "\n".join(lines)
    assert code == 1 and "missed: CL-09" in text  # only CL-09 misses, and the command does not hide it
    assert text.count(" MISS ") == 1


def test_the_command_writes_a_calibration_the_loader_accepts_and_a_report(command_run):
    folder, _, _ = command_run
    written = load_spec(folder / "spec").calibration
    committed = SPEC.calibration
    assert written.checkout_start_scale == pytest.approx(committed.checkout_start_scale, abs=0.01)  # re-derivable
    assert written.sensitivities() == committed.sensitivities()  # without --resolve they are carried over
    report = (folder / "docs" / "calibration.md").read_text()
    assert "| CL-05 |" in report and "| CL-13 |" in report and "baseline kpi" in report


def test_check_mode_writes_nothing(tmp_path, real_catalog_path):
    shutil.copytree(default_spec_dir(), tmp_path / "spec")
    before = (tmp_path / "spec" / "calibration.toml").read_text()
    calibrate.run(real_catalog_path, write=False, spec_dir=tmp_path / "spec", out=lambda _: None)
    assert (tmp_path / "spec" / "calibration.toml").read_text() == before and not (tmp_path / "docs").exists()
