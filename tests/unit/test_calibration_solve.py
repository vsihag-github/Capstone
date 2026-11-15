"""The calibration solver and the spec pieces it relies on (plan step 3, section 6): bisection, overrides, the target basis."""

import pytest

from rca.calibration.solve import Unreachable, bisect, calibrated, with_knob
from rca.core.spec import load_spec
from rca.core.spec.calibration import CalibrationSpec


# ------------------------------------------------------------------------------------------------------------ bisection
def test_bisect_finds_the_value_of_a_rising_measure():
    solution = bisect(lambda x: 0.1 * x, 0.35, 0, 10, "knob")
    assert solution.value == pytest.approx(3.5, abs=0.05) and solution.reached == pytest.approx(0.35, abs=0.004)


def test_bisect_finds_the_value_of_a_falling_measure():
    solution = bisect(lambda x: 1 - 0.1 * x, 0.35, 0, 10, "knob")
    assert solution.value == pytest.approx(6.5, abs=0.05)


def test_bisect_works_on_a_curved_response_and_counts_its_steps():
    solution = bisect(lambda x: x**3 / 1000, 0.2, 0, 10, "knob")
    assert solution.value == pytest.approx(200 ** (1 / 3), abs=0.1) and 1 <= solution.steps <= 14


def test_a_target_outside_the_range_is_reported_with_how_far_the_range_gets():
    with pytest.raises(Unreachable) as caught:
        bisect(lambda x: 0.1 * x, 2.0, 0, 5, "unavailable_share")
    assert "unavailable_share from 0 to 5" in str(caught.value) and caught.value.at_high == 0.5
    assert caught.value.target == 2.0


def test_a_target_at_the_edge_of_the_range_is_still_reachable():
    assert bisect(lambda x: 0.1 * x, 0.5, 0, 5).value == pytest.approx(5, abs=0.1)


def test_it_stops_after_the_step_limit_with_its_best_value():
    solution = bisect(lambda x: 0.1 * x, 0.3333, 0, 10, tolerance=1e-12, max_steps=5)
    assert solution.steps == 5 and abs(solution.value - 3.333) < 0.35


# -------------------------------------------------------------------------------------------------- the spec's overrides
def test_with_knob_changes_one_knob_of_one_fault_and_nothing_else():
    incident = next(i for i in load_spec().checklist.incident if i.id == "CL-06")  # ranking and inventory
    changed = with_knob(incident, 1, "unavailable_share", 0.5)
    assert changed.faults[1].knobs["unavailable_share"] == 0.5
    assert changed.faults[0] == incident.faults[0] and changed.faults[1].slice == incident.faults[1].slice
    assert incident.faults[1].knobs["unavailable_share"] != 0.5  # the original is untouched (the models are frozen)


def test_with_knob_can_add_a_knob_the_fault_did_not_set():
    incident = next(i for i in load_spec().checklist.incident if i.id == "CL-13")
    assert "delivery_fee" in with_knob(incident, 0, "delivery_fee", 9.0).faults[0].knobs


def test_a_calibrated_spec_changes_the_behaviour_and_leaves_the_original_alone():
    spec = load_spec()
    candidate = calibrated(spec, patience_scale_ms=111.0, relevance_exponent=2.5)
    assert candidate.behaviour.patience_scale_ms == 111.0 and candidate.behaviour.relevance_exponent == 2.5
    assert spec.behaviour.patience_scale_ms != 111.0


def test_behaviour_is_the_starting_values_for_whatever_calibration_leaves_unset():
    spec = load_spec().model_copy(update={"calibration": CalibrationSpec(patience_scale_ms=123.0)})
    assert spec.behaviour.patience_scale_ms == 123.0
    assert spec.behaviour.price_elasticity == spec.shop.behaviour.price_elasticity  # not overridden
    assert spec.behaviour.think_sigma == spec.shop.behaviour.think_sigma


def test_only_the_tuned_sensitivities_are_listed():
    assert CalibrationSpec().sensitivities() == {}
    assert CalibrationSpec(price_elasticity=2.0, click_scale=1.1).sensitivities() == {
        "price_elasticity": 2.0
    }  # scales are not sensitivities


def test_the_committed_calibration_is_the_one_in_force():
    spec = load_spec()
    assert spec.calibration.relevance_exponent is not None and spec.calibration.patience_scale_ms is not None
    assert spec.behaviour.relevance_exponent == spec.calibration.relevance_exponent
    assert spec.behaviour.delivery_fee_sensitivity == spec.calibration.delivery_fee_sensitivity


# ------------------------------------------------------------------------------------------------------ the target basis
def test_two_targets_are_measured_in_their_slice_and_the_rest_across_the_shop():
    by_id = {i.id: i for i in load_spec().checklist.incident}
    assert {label for label, i in by_id.items() if i.target_basis == "slice"} == {
        "CL-02",
        "CL-04",
    }  # the cards say "about 35% there"
    assert all(i.target_basis == "overall" for label, i in by_id.items() if label not in ("CL-02", "CL-04"))
