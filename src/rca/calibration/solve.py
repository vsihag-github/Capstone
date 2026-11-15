"""Solve for the number that makes an incident land at its target (plan step 3, section 6).

What an incident does grows (or falls) steadily with a knob or with a global sensitivity, so a bisection finds the value.
Each step simulates the incident with the lab's no-fault control, which costs a few seconds. If the target lies outside what
the number can do within its range, `Unreachable` says how far the range gets, so a target that cannot be met is reported
rather than papered over.
"""

from collections.abc import Callable
from dataclasses import dataclass

from rca.calibration.measure import Lab, Measurement
from rca.core.spec import Spec
from rca.core.spec.incidents import Incident
from rca.telemetry.aggregates import Aggregates

Goal = Callable[[Measurement], float]


class Unreachable(Exception):
    def __init__(self, name: str, low: float, high: float, at_low: float, at_high: float, target: float):
        self.name, self.target, self.at_low, self.at_high = name, target, at_low, at_high
        super().__init__(
            f"{name} from {low:g} to {high:g} moves the measure only from {at_low:.3f} to {at_high:.3f}, not to {target:.3f}"
        )


@dataclass(frozen=True)
class Solution:
    name: str
    value: float
    reached: float  # what the measure came to at `value`
    steps: int


def bisect(
    reached: Callable[[float], float],
    target: float,
    low: float,
    high: float,
    name: str = "value",
    tolerance: float = 0.004,
    max_steps: int = 14,
) -> Solution:
    """The value in [low, high] where `reached(value)` is within `tolerance` of `target` (the measure only rises or falls)."""
    at_low, at_high = reached(low), reached(high)
    if not min(at_low, at_high) - tolerance <= target <= max(at_low, at_high) + tolerance:
        raise Unreachable(name, low, high, at_low, at_high, target)
    rising, value, got = at_high > at_low, high, at_high
    for step in range(1, max_steps + 1):
        value = (low + high) / 2
        got = reached(value)
        if abs(got - target) <= tolerance:
            return Solution(name, value, got, step)
        if (got < target) == rising:
            low = value
        else:
            high = value
    return Solution(name, value, got, max_steps)


def with_knob(incident: Incident, fault_index: int, knob: str, value: float) -> Incident:
    """The incident with one knob of one of its faults set to `value`."""
    faults = list(incident.faults)
    faults[fault_index] = faults[fault_index].model_copy(update={"knobs": {**faults[fault_index].knobs, knob: value}})
    return incident.model_copy(update={"faults": faults})


def calibrated(spec: Spec, **changes: float) -> Spec:
    """The spec with some calibration numbers changed (a candidate; nothing is written)."""
    return spec.model_copy(update={"calibration": spec.calibration.model_copy(update=changes)})


def kpi_goal(measurement: Measurement) -> float:
    return measurement.kpi_drop


def stage_goal(stage: str) -> Goal:
    return lambda measurement: measurement.stage_drop(stage)


def solve_knob(
    lab: Lab,
    control: tuple[Aggregates, object],
    incident: Incident,
    fault_index: int,
    knob: str,
    goal: Goal,
    target: float,
    low: float,
    high: float,
    **options,
) -> Solution:
    """The value of `knob` of fault `fault_index` that makes `goal(measurement)` equal `target`."""

    def reached(value: float) -> float:
        return goal(lab.measure(with_knob(incident, fault_index, knob, value), control))

    return bisect(reached, target, low, high, knob, **options)


def solve_sensitivity(
    lab: Lab, name: str, incident: Incident, goal: Goal, target: float, low: float, high: float, **options
) -> Solution:
    """The value of the global sensitivity `name` (see `CalibrationSpec`) that makes `goal(measurement)` equal `target`. Each step
    rebuilds the lab for the candidate and its own control, as the baseline depends on the sensitivities."""

    def reached(value: float) -> float:
        candidate = lab.with_spec(calibrated(lab.spec, **{name: value}))
        return goal(candidate.measure(incident, candidate.simulate()))

    return bisect(reached, target, low, high, name, **options)
