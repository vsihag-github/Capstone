"""The CUSUM arithmetic (plan step 4, section 2), on hand-made series with sums worked out by hand."""

from datetime import datetime, timedelta

import pytest

from rca.detector import cusum

T0 = datetime(2026, 1, 1)
N_BASE = 10**12  # a baseline so large that its own uncertainty does not matter: the variance is n * p0 * q


def bucket(i: int) -> datetime:
    return T0 + timedelta(minutes=5 * i)


def run(counts, k=1.0, h=5.0, p0=0.1, n=1000, n_base=N_BASE):
    state, steps = cusum.CusumState(), []
    for i, x in enumerate(counts):
        steps.append(cusum.update(state, cusum.shortfall_z(n, x, p0, n_base), k, h, bucket(i)))
    return state, steps


def test_the_shortfall_score_is_the_missing_carts_in_standard_deviations():
    # expected 100 of 1000 at 10%; variance 1000 * 0.1 * 0.9 = 90; sd 9.4868
    assert cusum.shortfall_z(1000, 80, 0.1, N_BASE) == pytest.approx(20 / 9.4868, abs=1e-3)
    assert cusum.shortfall_z(1000, 100, 0.1, N_BASE) == 0
    assert cusum.shortfall_z(1000, 120, 0.1, N_BASE) < 0  # more than expected scores below zero


def test_the_baselines_own_uncertainty_widens_the_variance():
    sure = cusum.shortfall_z(1000, 80, 0.1, N_BASE)
    unsure = cusum.shortfall_z(1000, 80, 0.1, 5000)  # variance times (1 + 1000/5000) = 1.2
    assert unsure == pytest.approx(sure / 1.2**0.5, rel=1e-6)


def test_known_sums_and_an_alarm_at_a_known_bucket():
    # 100, 80, 70, 60 carts of 1000 -> z = 0, 2.108, 3.162, 4.216; with k = 1: S = 0, 1.108, 3.270, 6.487: alarm on bucket 3
    state, steps = run([100, 80, 70, 60])
    assert [s.s for s in steps] == pytest.approx([0.0, 1.1082, 3.2705, 6.4868], abs=1e-3)
    assert [s.alarm is not None for s in steps] == [False, False, False, True]
    alarm = steps[3].alarm
    assert alarm.bucket_start == bucket(3) and alarm.s == pytest.approx(6.4868, abs=1e-3)
    assert alarm.onset == bucket(1)  # the last run of positive sums began at bucket 1, where the first shortfall came


def test_good_news_is_forgotten_the_sum_never_goes_below_zero():
    _, steps = run([100, 130, 140, 100])  # far more carts than expected
    assert [s.s for s in steps] == [0, 0, 0, 0]


def test_the_alarm_is_raised_once_and_the_monitor_stays_in_alarm_until_the_sum_falls_below_one():
    state, steps = run([100, 80, 70, 60] + [100] * 7)  # after the alarm, the score caps at h and falls by k = 1
    assert [s.alarm is not None for s in steps].count(True) == 1
    assert [s.s for s in steps[4:]] == pytest.approx([5, 4, 3, 2, 1, 0, 0], abs=1e-3)
    assert [s.cleared for s in steps].index(True) == 9  # S = 0 is below 1: that bucket clears it
    assert state.in_alarm is False and state.run_start is None


def test_long_fault_cannot_make_recovery_take_days():
    state, steps = run([20] * 300 + [100] * 10)
    assert steps[0].alarm is not None
    assert all(not step.cleared for step in steps[:300])
    assert max(step.s for step in steps[1:300]) <= 5.0
    assert steps[304].cleared  # after five normal buckets, independent of the fault's length
    assert state.in_alarm is False


def test_a_crossing_after_it_cleared_is_a_new_alarm_a_flap():
    _, steps = run([100, 80, 70, 60] + [100] * 7 + [70, 60, 60])
    alarms = [i for i, s in enumerate(steps) if s.alarm]
    assert alarms == [3, 12]  # two alarms: the second is a flap (S = 2.16 at bucket 11, then 5.38 at bucket 12)
    assert steps[12].alarm.onset == bucket(11)  # its own run began where S left zero again


def test_a_sum_that_is_still_above_one_does_not_alarm_again():
    # back to normal for a while but not long enough to clear; a second dip crosses h again, with the monitor still in alarm
    _, steps = run([100, 80, 70, 60, 100, 100, 70, 60, 60])
    assert [i for i, s in enumerate(steps) if s.alarm] == [3]


def test_a_single_huge_shortfall_alarms_at_once_and_the_onset_is_that_bucket():
    _, steps = run([20])  # z = 8.4
    assert steps[0].alarm is not None and steps[0].alarm.onset == bucket(0)


def test_the_run_start_resets_whenever_the_sum_returns_to_zero():
    # bucket 1 lifts S to 0.054 (a run starts); bucket 2 returns it to zero (the run is forgotten); bucket 5 starts a new one
    state, steps = run([100, 90, 100, 100, 100, 80])
    assert steps[1].s == pytest.approx(0.0541, abs=1e-3) and steps[2].s == 0
    assert state.run_start == bucket(5)


# ------------------------------------------------------------------------------------------------------ choosing k and h
def test_k_for_the_whole_shop_is_about_one_point_seven():
    # n about 2,780 sessions in a bucket, p0 about 0.091: a 20% drop shifts z by 0.2 * sqrt(n p0 / q) = 3.3, so k is half of that
    assert cusum.allowance(0.20, 2780, 0.091) == pytest.approx(1.7, abs=0.05)


def test_k_for_toys_is_about_one_half():
    assert cusum.allowance(0.20, 280, 0.091) == pytest.approx(0.55, abs=0.1)  # the plan says about 0.5


def test_a_smaller_drop_to_catch_means_a_smaller_allowance():
    assert cusum.allowance(0.10, 2780, 0.091) == pytest.approx(cusum.allowance(0.20, 2780, 0.091) / 2)


def test_solve_h_inverts_the_siegmund_formula():
    for k in (0.5, 1.0, 1.7):
        h = cusum.solve_h(k, 24192)
        assert cusum.siegmund_arl(k, h) == pytest.approx(24192, rel=1e-6)


def test_a_higher_threshold_means_longer_between_false_alarms():
    assert cusum.siegmund_arl(1.0, 6) > cusum.siegmund_arl(1.0, 5) > cusum.siegmund_arl(1.0, 4)
