"""CUSUM on one monitor (plan step 4, section 2): pure arithmetic, no data access and no clock.

For each new final bucket the monitor turns its add-to-cart (or checkout) count into a shortfall score `z`, adds it to a running
sum that forgets good news (`S = max(0, S + z - k)`), and alarms when the sum reaches `h`. Once alarmed, the sum is capped
at `h`: a fault lasting days must not require days of healthy data before recovery. It clears below 1; a later crossing is a flap.
"""

import math
from dataclasses import dataclass
from datetime import datetime

CLEAR_BELOW = 1.0  # a monitor in alarm clears when its sum falls below this


@dataclass
class CusumState:
    s: float = 0.0  # bounded at h while alarmed; before alarm retains the true crossing score
    in_alarm: bool = False
    run_start: datetime | None = None  # the first bucket of the current run of buckets with S above 0


@dataclass(frozen=True)
class Alarm:
    bucket_start: datetime
    s: float  # the sum when it crossed
    onset: datetime  # estimated: where the run of positive sums that ended in this alarm began


@dataclass(frozen=True)
class Step:
    z: float
    s: float
    alarm: Alarm | None  # set on the bucket where the monitor goes into alarm
    cleared: bool  # set on the bucket where it comes out again


def shortfall_z(n: int, x: int, p0: float, n_base: int) -> float:
    """How many standard deviations fewer than expected: positive when the count `x` of `n` is below the baseline rate `p0`.

    The variance includes the uncertainty of the baseline itself, which was estimated from `n_base` observations.
    """
    variance = n * p0 * (1 - p0) * (1 + n / n_base)
    return (n * p0 - x) / math.sqrt(variance)


def update(state: CusumState, z: float, k: float, h: float, bucket_start: datetime) -> Step:
    """Fold one bucket's score into the state (changed in place) and say whether it alarmed or cleared."""
    previous = state.s
    state.s = max(0.0, previous + z - k)
    if state.in_alarm:
        state.s = min(state.s, h)  # bound recovery time without changing pre-alarm detection
    if state.s == 0.0:
        state.run_start = None
    elif previous == 0.0:
        state.run_start = bucket_start
    alarm, cleared = None, False
    if not state.in_alarm and state.s >= h:
        state.in_alarm = True
        alarm = Alarm(bucket_start, state.s, state.run_start or bucket_start)
    elif state.in_alarm and state.s < CLEAR_BELOW:
        state.in_alarm, cleared = False, True
    return Step(z, state.s, alarm, cleared)


# ------------------------------------------------------------------------------------------------------ choosing k and h
def allowance(relative_drop: float, typical_n: float, p0: float) -> float:
    """k: half the shift in z that a drop of this size causes in a bucket of typical size (the shift to catch, over two)."""
    return relative_drop * math.sqrt(typical_n * p0 / (1 - p0)) / 2


def siegmund_arl(k: float, h: float) -> float:
    """The average number of buckets between false alarms of a one-sided CUSUM of standard normal scores (Siegmund)."""
    b = 2 * k * (h + 1.166)
    return (math.exp(b) - b - 1) / (2 * k * k)


def solve_h(k: float, target_arl: float, low: float = 0.5, high: float = 60.0) -> float:
    """The threshold at which the approximation gives `target_arl` buckets between false alarms: a first guess for the tuner."""
    for _ in range(80):
        middle = (low + high) / 2
        low, high = (middle, high) if siegmund_arl(k, middle) < target_arl else (low, middle)
    return high
