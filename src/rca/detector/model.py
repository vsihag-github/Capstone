"""The fault-free model the detector is tuned on (plan step 4, section 3): binomial counts per cell and bucket.

Much cheaper than the full simulator, which the tuning does not need (no shoppers, no faults to carry out), and it keeps what
the old probe left out: segments with their own baselines, the daily rhythm in traffic and in conversion, the baseline itself
estimated from the previous seven days of the same simulated data, and **the timing of events**.

The last one matters for the two stage monitors. A KPI count belongs to the bucket its session began in, so it is a plain
binomial. A stage count is counted in the bucket where the event *happens*: a checkout starts about 45 seconds after its cart
and the order about a minute after that, so a good share of each bucket's orders come from checkouts started in the bucket
before. The rate of a bucket (orders over starts) then wobbles far more than a binomial would: measured on the simulated history,
the score has a standard deviation of 2.1 for completion, with strong negative autocorrelation. The model reproduces the
mechanism from the specification's own think times (a fitted fudge factor would have been a guess), and agrees with the
simulator on the spread, the autocorrelation and the correlation between stages.

Everything is vectorised over *lanes* (independent runs) so a hundred fault-free weeks or a few hundred fault onsets cost seconds.
"""

from dataclasses import dataclass

import numpy as np

from rca.core.constants import LIMITS
from rca.core.spec import Spec
from rca.core.spec.shop import Behaviour
from rca.detector.cusum import CLEAR_BELOW
from rca.detector.monitors import Monitor, build_monitors

BUCKETS_PER_HOUR = 60 // LIMITS.bucket_minutes
BUCKETS_PER_DAY = 24 * BUCKETS_PER_HOUR
BUCKETS_PER_WEEK = 7 * BUCKETS_PER_DAY
LAG_BUCKETS = 4  # events land in the bucket of their session or up to three later (a quarter of an hour covers every wait)


@dataclass(frozen=True)
class Counts:
    """What happened in each bucket and cell: arrays of shape (lanes, buckets, cells)."""

    sessions: np.ndarray
    atc: np.ndarray  # sessions that began in the bucket and added to the cart (session-attributed, as the KPI counts them)
    carts: np.ndarray  # cart events in the bucket (event-attributed)
    starts: np.ndarray  # checkouts started in the bucket
    orders: np.ndarray  # orders placed in the bucket


class LagKernels:
    """Where an event lands: the chance it falls `j` buckets after the bucket of the event it follows, for each stage.

    The cart follows the session's start (a search-to-click wait and a click-to-cart wait), the checkout follows the cart, the
    order follows the checkout. Each wait is the simulator's own lognormal around the specification's median, and the earlier
    event is taken at a uniform moment of its bucket. Worked out once by drawing a few hundred thousand events."""

    def __init__(self, behaviour: Behaviour, samples: int = 400_000, seed: int = 0):
        rng = np.random.default_rng(seed)
        width = LIMITS.bucket_minutes * 60

        def wait(median: float) -> np.ndarray:
            return median * np.exp(behaviour.think_sigma * rng.standard_normal(samples))

        def kernel(lag: np.ndarray) -> np.ndarray:
            begin = rng.random(samples) * width  # where in its bucket the earlier event happened, in seconds
            landed = np.minimum(((begin + lag) // width).astype(int), LAG_BUCKETS - 1)
            return np.bincount(landed, minlength=LAG_BUCKETS) / samples

        self.cart = kernel(wait(behaviour.think_search_to_click_s) + wait(behaviour.think_click_to_cart_s))
        self.start = kernel(wait(behaviour.think_cart_to_checkout_s))
        self.order = kernel(wait(behaviour.think_checkout_to_payment_s))


def spread(rng: np.random.Generator, cohort: np.ndarray, kernel: np.ndarray) -> np.ndarray:
    """Events from cohorts (lanes, T, cells), landing in their own bucket or later as `kernel` says (a multinomial split)."""
    landed_in = np.zeros_like(cohort)
    remaining, left = cohort, 1.0
    for later, chance in enumerate(kernel):
        landed = remaining if later == len(kernel) - 1 else rng.binomial(remaining, min(1.0, chance / left))
        remaining, left = remaining - landed, left - chance
        landed_in[:, later:, :] += landed[:, : cohort.shape[1] - later, :]
    return landed_in


class ShopModel:
    def __init__(self, spec: Spec):
        shop = spec.shop
        self.rhythm, self.scale = shop.rhythm, shop.scale
        self.cells = shop.cells()
        shares, rates = shop.cell_shares(), shop.cell_rates()
        self.share = np.array([shares[c] for c in self.cells])
        self.click_p = np.array([rates[c][0] for c in self.cells])
        self.cart_p = np.array([rates[c][1] for c in self.cells])
        self.sessions_per_bucket = self.scale.sessions_per_hour / BUCKETS_PER_HOUR
        self.monitors: list[Monitor] = build_monitors(spec.thresholds)
        self.masks = np.array([m.mask(self.cells) for m in self.monitors]).astype(float)  # (monitors, cells)
        self.min_count = spec.thresholds.stages.min_monitor_count
        self.lags = LagKernels(shop.behaviour)

    # ------------------------------------------------------------------------------------------------------------- draws
    def hour_of_day(self, buckets: np.ndarray) -> np.ndarray:
        """The hour (with a fraction) at the middle of buckets, counted from midnight."""
        return ((np.asarray(buckets) + 0.5) * LIMITS.bucket_minutes / 60) % 24

    def draw(self, rng: np.random.Generator, buckets: np.ndarray, cart=None, start=None, complete=None) -> Counts:
        """Counts for `buckets` (shape (lanes, T), absolute bucket numbers from a midnight). `cart`, `start` and `complete` are
        optional multipliers of those chances, shape (lanes, T, cells): how a fault is expressed."""
        lanes = buckets.shape[0]
        earlier = buckets[:, :1] - np.arange(LAG_BUCKETS, 0, -1)[None, :]  # cohorts whose events still land in the first bucket
        every = np.concatenate([earlier, buckets], axis=1)

        def padded(factor):
            return 1.0 if factor is None else np.concatenate([np.ones((lanes, LAG_BUCKETS, factor.shape[2])), factor], axis=1)

        hours = self.hour_of_day(every)
        lam = self.share * self.sessions_per_bucket * self.rhythm.traffic_multiplier(hours)[..., None]
        sessions = rng.poisson(lam)
        clicks = rng.binomial(sessions, self.click_p)
        atc = rng.binomial(clicks, np.clip(self.cart_p * self.rhythm.kpi_multiplier(hours)[..., None] * padded(cart), 0, 1))
        carts = spread(rng, atc, self.lags.cart)  # cart events, in the bucket where each happens
        # each stage is a thinning of the events that really happened before it (an order is one of the checkouts that started)
        decided = rng.binomial(carts, np.clip(self.scale.checkout_start_share * padded(start), 0, 1))
        starts = spread(rng, decided, self.lags.start)
        paid = rng.binomial(starts, np.clip(self.scale.checkout_completion_share * padded(complete), 0, 1))
        orders = spread(rng, paid, self.lags.order)
        keep = slice(LAG_BUCKETS, None)
        return Counts(sessions[:, keep], atc[:, keep], carts[:, keep], starts[:, keep], orders[:, keep])

    def series(self, counts: Counts) -> tuple[np.ndarray, np.ndarray]:
        """(n, x) of every monitor, shape (lanes, T, monitors): each monitor's denominator and numerator over its cells."""
        field = {
            "sess_started": counts.sessions,
            "sess_atc": counts.atc,
            "ev_carts": counts.carts,
            "ev_checkout_starts": counts.starts,
            "ev_orders": counts.orders,
        }
        n = np.stack([field[m.denominator] @ self.masks[i] for i, m in enumerate(self.monitors)], axis=-1)
        x = np.stack([field[m.numerator] @ self.masks[i] for i, m in enumerate(self.monitors)], axis=-1)
        return n, x


# ---------------------------------------------------------------------------------------------------------- the baseline
def hourly(values: np.ndarray) -> np.ndarray:
    """Sum buckets (lanes, T, monitors) into whole hours (lanes, T / 12, monitors)."""
    lanes, buckets, monitors = values.shape
    return values.reshape(lanes, buckets // BUCKETS_PER_HOUR, BUCKETS_PER_HOUR, monitors).sum(axis=2)


def baselines(n: np.ndarray, x: np.ndarray, history_days: int = LIMITS.history_days) -> tuple[np.ndarray, np.ndarray]:
    """For each hour, the pooled rate of the same hour of the day over the previous `history_days` days, and how many observations
    it pools: (p0, n_base), shape (lanes, hours, monitors). The first `history_days` days have none (NaN)."""
    n_hours, x_hours = hourly(n), hourly(x)
    pooled_n, pooled_x = np.zeros_like(n_hours, dtype=float), np.zeros_like(x_hours, dtype=float)
    for day in range(1, history_days + 1):
        shift = 24 * day
        pooled_n[:, shift:] += n_hours[:, :-shift]
        pooled_x[:, shift:] += x_hours[:, :-shift]
    first = 24 * history_days
    pooled_n[:, :first] = np.nan
    return pooled_x / pooled_n, pooled_n


def shortfall(n: np.ndarray, x: np.ndarray, p0: np.ndarray, n_base: np.ndarray) -> np.ndarray:
    """The shortfall score of every bucket (see `cusum.shortfall_z`), given each bucket's baseline."""
    return (n * p0 - x) / np.sqrt(n * p0 * (1 - p0) * (1 + n / n_base))


# ---------------------------------------------------------------------------------------------------------- the CUSUM
def run_cusum(z: np.ndarray, valid: np.ndarray, k: np.ndarray, h: np.ndarray, start: np.ndarray | None = None):
    """The CUSUM of `cusum.update`, over many lanes at once. `z` and `valid` are (lanes, T); `k` and `h` are per lane.

    Returns (alarms per lane, the first bucket at or after `start` where each lane alarmed, or -1). A bucket that is not valid
    (too little data) leaves the sum as it was, exactly as the live engine does."""
    lanes, buckets = z.shape
    s, in_alarm = np.zeros(lanes), np.zeros(lanes, dtype=bool)
    alarms, first = np.zeros(lanes, dtype=int), np.full(lanes, -1)
    everything_valid = bool(valid.all())
    for t in range(buckets):
        grown = np.maximum(0.0, s + z[:, t] - k)
        grown = np.where(in_alarm, np.minimum(grown, h), grown)
        s = grown if everything_valid else np.where(valid[:, t], grown, s)
        crossing = ~in_alarm & (s >= h)
        if not everything_valid:
            crossing &= valid[:, t]
        alarms += crossing
        if start is not None:
            first = np.where(crossing & (first < 0) & (t >= start), t, first)
        in_alarm = crossing | (in_alarm & (s >= CLEAR_BELOW))
    return alarms, first
