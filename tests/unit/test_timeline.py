"""`simulate_range` and the state timeline (plan step 3): incidents injected through the real operator become segments."""

from datetime import timedelta

import pytest

from rca.core.constants import INJECTION_SETTLE_MINUTES
from rca.core.spec import load_spec
from rca.shop.operator import Operator
from rca.simulator import behaviour as bh
from rca.simulator.backfill import Backfill, state_fingerprint
from rca.simulator.timeline import simulate_range, state_timeline
from rca.telemetry.aggregates import Aggregates
from rca.telemetry.schema import minute_key
from rca.truth.store import TruthStore


@pytest.fixture
def lab(world, tmp_path):
    operator = Operator(world, TruthStore(tmp_path / "truth.db"))
    checklist = {incident.id: incident for incident in world.spec.checklist.incident}
    start = world.clock.now()
    return type(
        "Lab",
        (),
        {"world": world, "operator": operator, "checklist": checklist, "start": start, "end": start + timedelta(hours=3)},
    )()


def timeline(lab, label, minutes_in=60):
    return state_timeline(lab.world, lab.end, lab.operator, lab.checklist[label], lab.start + timedelta(minutes=minutes_in))


def test_with_no_incident_there_is_one_segment_and_the_clock_stays_put(lab):
    segments = state_timeline(lab.world, lab.end)
    assert len(segments) == 1 and (segments[0].start, segments[0].end) == (lab.start, lab.end)
    assert lab.world.clock.now() == lab.start


def test_an_incident_needs_the_operator_and_a_time(lab):
    with pytest.raises(ValueError, match="operator"):
        state_timeline(lab.world, lab.end, None, lab.checklist["CL-05"], lab.start)


def test_a_fault_that_starts_at_once_splits_the_run_at_the_injection(lab):
    segments = timeline(lab, "CL-05")  # latency, until fixed
    assert [(s.start, s.end) for s in segments] == [
        (lab.start, lab.start + timedelta(hours=1)),
        (lab.start + timedelta(hours=1), lab.end),
    ]
    assert segments[0].latency_factor == 1.0 and segments[1].latency_factor == 5.0
    assert lab.world.clock.now() == lab.end


def test_a_transient_fault_recovers_by_itself(lab):
    segments = timeline(lab, "CL-10")  # a latency spike that begins on a bucket boundary and lasts a few minutes
    assert len(segments) == 3
    assert [s.latency_factor for s in segments] == [1.0, lab.checklist["CL-10"].faults[0].knobs["slowdown_factor"], 1.0]
    slow = segments[1]
    assert slow.start == lab.start + timedelta(hours=1)
    assert slow.end - slow.start == timedelta(minutes=lab.checklist["CL-10"].faults[0].duration_minutes)


def test_a_scheduled_second_fault_changes_the_shop_when_it_is_due(lab):
    segments = timeline(lab, "CL-06")  # ranking at once, inventory five minutes later
    starts = [s.start - lab.start for s in segments]
    assert starts == [timedelta(0), timedelta(minutes=60), timedelta(minutes=65)]
    assert segments[1].tables.quality.mean() < segments[0].tables.quality.mean()  # the ranker changed first
    assert segments[2].tables.available.mean() < segments[1].tables.available.mean()  # then the stock


def reset_and_settle(lab):
    """Back to the baseline, then past the settling window the operator enforces before the next fault."""
    lab.operator.reset()
    lab.world.clock.advance(INJECTION_SETTLE_MINUTES * 60)


def test_segments_cover_the_run_without_gaps_or_overlaps(lab):
    for label in ("CL-02", "CL-06", "CL-10", "CL-13"):
        world_start = lab.world.clock.now()
        segments = state_timeline(lab.world, world_start + timedelta(hours=3), lab.operator, lab.checklist[label], world_start)
        assert segments[0].start == world_start and segments[-1].end == world_start + timedelta(hours=3)
        assert all(a.end == b.start for a, b in zip(segments, segments[1:], strict=False)), label
        reset_and_settle(lab)  # the next incident starts from the baseline again


def test_the_fingerprint_changes_with_every_kind_of_fault(lab):
    baseline = state_fingerprint(lab.world)
    seen = {baseline}
    for label in ("CL-01", "CL-02", "CL-03", "CL-04", "CL-05", "CL-08", "CL-12", "CL-13"):
        lab.operator.inject(label)
        seen.add(state_fingerprint(lab.world))
        reset_and_settle(lab)
        assert state_fingerprint(lab.world) == baseline, f"{label} left something behind"
    assert len(seen) == 9  # each of the eight is a different state from the baseline and from the others


def test_simulate_range_runs_the_segments_and_a_fault_lowers_what_it_should(lab):
    spec = load_spec()
    baseline = bh.build_baseline(spec, lab.world.catalog)
    engine = Backfill(spec, lab.world.catalog, baseline, [], 0.5)
    control, faulty = Aggregates(), Aggregates()
    simulate_range(engine, lab.world, lab.end, 3, control)
    assert sum(c["sess_started"] for c in control.minutes.values()) > 0
    # the clock did not move for the control, so the same start serves the faulty run
    snapshots = simulate_range(
        engine, lab.world, lab.end, 3, faulty, lab.operator, lab.checklist["CL-05"], lab.start + timedelta(hours=1)
    )
    assert len(snapshots) >= 3
    clicks = lambda sink, lo, hi: sum(c["sess_click"] for (m, _), c in sink.minutes.items() if lo <= m < hi)  # noqa: E731
    cut = minute_key(lab.start + timedelta(hours=1))
    assert clicks(faulty, "0", cut) == clicks(control, "0", cut)  # same seed, same state: the first hour is identical
    assert clicks(faulty, cut, "9") < 0.8 * clicks(control, cut, "9")  # then the slow search costs clicks
