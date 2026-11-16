"""The detector on the shop's REAL simulated history (plan step 4): the check that caught the stage monitors crying wolf.

The tuner works on a model of the shop's counts. A model is only worth trusting if the real simulator agrees with it, so these
run the committed thresholds on twelve days of real, fault-free, simulated telemetry and compare what the detector sees there
with what the tuner assumed.
"""

from datetime import UTC, timedelta

import numpy as np
import pytest

from rca.core.clock import FakeClock
from rca.core.spec import load_spec
from rca.detector import model as m
from rca.detector.data import first_minute, monitor_series, read_table
from rca.detector.engine import Detector
from rca.detector.monitors import build_monitors
from rca.telemetry.reader import open_read_only

SPEC = load_spec()
MONITORS = build_monitors(SPEC.thresholds)
CELLS = SPEC.shop.cells()
DAYS = 12  # a week of baseline and five days to watch


@pytest.fixture(scope="module")
def history(real_history_folder):
    return open_read_only(real_history_folder / "telemetry.db")


@pytest.fixture(scope="module")
def real_scores(history):
    """The raw shortfall score of every monitor over the days after the first week, as the tuner computes it."""
    begin = first_minute(history)
    table = read_table(history, begin, begin + timedelta(days=DAYS), {c: i for i, c in enumerate(CELLS)})
    series = [monitor_series(table.counts, mon, mon.mask(CELLS)) for mon in MONITORS]
    n = np.stack([s[0] for s in series], axis=-1)[None]
    x = np.stack([s[1] for s in series], axis=-1)[None]
    p0, n_base = m.baselines(n, x)
    first = 7 * m.BUCKETS_PER_DAY
    z = m.shortfall(n, x, np.repeat(p0, m.BUCKETS_PER_HOUR, axis=1), np.repeat(n_base, m.BUCKETS_PER_HOUR, axis=1))
    return z[0, first:]


def watch(history) -> list:
    begin = first_minute(history)
    detector = Detector(history, SPEC.thresholds, MONITORS, CELLS)
    for state in detector.states.values():
        state.next_bucket = begin + timedelta(days=7)  # from the end of the first week: the baseline needs it
    return [d for d in detector.process(FakeClock().now() + timedelta(minutes=10)) if d.alarm]


def test_the_committed_thresholds_stay_quiet_on_five_days_of_real_fault_free_history(history):
    alarms = watch(history)
    assert len(alarms) <= 3, [(a.monitor, a.bucket_start) for a in alarms]  # the tuned expectation is about one in 5 days
    assert not [a for a in alarms if a.monitor.startswith("stage:")]  # before the stages were modelled right: dozens a week


def test_the_real_simulators_score_spread_is_the_scale_the_tuner_committed(real_scores):
    """The model the thresholds were tuned on must agree with the simulator about how noisy each monitor is."""
    chosen = SPEC.thresholds.detector.monitors
    for i, monitor in enumerate(MONITORS):
        real = float(real_scores[:, i].std())
        assert real == pytest.approx(chosen[monitor.name]["scale"], rel=0.10), (monitor.name, real)


def test_a_kpi_score_is_a_plain_binomial_and_a_stage_score_is_not(real_scores):
    std = {mon.name: real_scores[:, i].std() for i, mon in enumerate(MONITORS)}
    assert all(0.93 < std[mon.name] < 1.07 for mon in MONITORS if not mon.is_stage)
    assert 1.05 < std["stage:checkout_start"] < 1.30 and 1.85 < std["stage:checkout_completion"] < 2.35


def test_a_stage_score_alternates_because_orders_follow_their_checkouts_one_bucket_late(real_scores):
    completion = real_scores[:, [mon.name for mon in MONITORS].index("stage:checkout_completion")]
    assert np.corrcoef(completion[:-1], completion[1:])[0, 1] < -0.25  # the footprint of the lag: a high bucket, then a low one


def test_the_real_history_has_a_full_week_and_starts_on_a_bucket_boundary(history):
    begin = first_minute(history)
    assert begin.minute % 5 == 0 and (FakeClock().now().replace(tzinfo=UTC) - begin.replace(tzinfo=UTC)) >= timedelta(
        days=DAYS - 0.01
    )
