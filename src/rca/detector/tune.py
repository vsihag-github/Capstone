"""Tune the detector (plan step 4, section 3): choose k and h for each of the 14 monitors, and measure what that buys.

0. **scale**: the score of a monitor is divided by its measured spread with no fault. It is 1 for the KPI monitors, whose counts
   are plain binomials, and larger for the stage monitors, whose events are counted where they happen (see `model.py`).
1. **k** comes from the drop the detector should catch (20% on the KPI monitors, 10% on the two stage monitors): half the shift in
   the score that such a drop causes in a bucket of typical size, in units of that scale.
2. **h** is solved for each monitor so that, with no fault, it alarms about once in 12 weeks. A single 12-week path gives 0 to 3
   alarms per monitor, which is mostly luck, so many independent paths are run at once and the average is matched.
3. A fresh run of fault-free weeks, with all 14 monitors together, counts the real total (target about 12, accept 6 to 20). If
   the monitors are not independent enough, or the extra ones push the total over the budget, the targets are tightened and h
   is solved again, as the plan asks.
4. **Delays**: a step drop at a random moment on top of each path's own baseline, for drops of 10, 20, 30 and 50%, giving the
   median and 90th percentile time from onset to alert. An alert is only possible when the trigger bucket is final, so the
   five-minute wait of the KPI monitors is included.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from rca.core.constants import LIMITS
from rca.core.spec import Spec
from rca.detector.cusum import allowance
from rca.detector.model import (
    BUCKETS_PER_DAY,
    BUCKETS_PER_HOUR,
    BUCKETS_PER_WEEK,
    ShopModel,
    baselines,
    run_cusum,
    shortfall,
)

DROPS = (0.10, 0.20, 0.30, 0.50)
BURN_IN, HORIZON = 24, 96  # buckets before the onset (the sum starts at zero there) and after it (eight hours)
MAX_TIGHTENINGS = 4

# decision D7's medians in minutes after onset, plus the five minutes the finality lag added: {monitor: {drop: minutes}}
D7_MEDIAN = {
    "all": {0.20: 15, 0.30: 10, 0.50: 10},
    "device:web": {0.20: 25, 0.30: 15, 0.50: 12.5},
    "category:home": {0.20: 30, 0.30: 20, 0.50: 15},
    "category:apparel": {0.20: 35, 0.30: 25, 0.50: 15},
    "category:toys": {0.20: 75, 0.30: 45, 0.50: 25},
}
SLICE_ONLY = (
    ("category:apparel", 0.50),
    ("category:toys", 0.50),
)  # a fault confined to one slice: its monitor against the shop's


@dataclass
class Paths:
    """Fault-free replicates: what the CUSUM sees, and the baselines a fault would later be compared with."""

    z: np.ndarray  # (monitors, replicates, buckets) shortfall scores after the first week
    valid: np.ndarray  # a bucket with too little data leaves the sum alone
    p0: np.ndarray  # (replicates, hours, monitors) the baseline rate of each hour
    n_base: np.ndarray
    typical_n: np.ndarray  # (monitors,) the mean bucket size
    mean_rate: np.ndarray  # (monitors,)
    scale: np.ndarray  # (monitors,) the spread of the raw score with no fault: 1 for a binomial rate; z is divided by it


@dataclass
class Result:
    names: list[str]
    k: np.ndarray
    h: np.ndarray
    scale: np.ndarray
    typical_n: np.ndarray
    mean_rate: np.ndarray
    false_alarms_per_path: np.ndarray  # (monitors,) the verification paths' mean for the span of the run
    verification_totals: np.ndarray  # alarms across all 14 monitors in each fresh path
    budget: tuple[int, int]
    delays: dict[str, dict[float, dict[str, float]]]
    slice_only: list[dict] = field(default_factory=list)
    settings: dict = field(default_factory=dict)

    @property
    def headline_total(self) -> float:
        """The 12-week false-alarm count: the median of the independent runs (one run's count is Poisson, so it is luck)."""
        return float(np.median(self.verification_totals))

    @property
    def share_of_runs_within_budget(self) -> float:
        low, high = self.budget
        return float(((self.verification_totals >= low) & (self.verification_totals <= high)).mean())

    @property
    def within_budget(self) -> bool:
        low, high = self.budget
        return bool(low <= self.headline_total <= high and low <= self.verification_totals.mean() <= high)


# ----------------------------------------------------------------------------------------------------------- fault-free
def simulate_paths(
    model: ShopModel, rng: np.random.Generator, weeks: int, replicates: int, scale: np.ndarray | None = None
) -> Paths:
    """`replicates` independent fault-free runs of `weeks` weeks (and the week of history their baselines need before that).

    The score of each monitor is divided by `scale`: given, or measured here as the spread of the raw score over all the runs."""
    first = LIMITS.history_days * BUCKETS_PER_DAY
    z, valid, p0s, nbs, size, rate_num, rate_den = [], [], [], [], 0.0, 0.0, 0.0
    buckets = np.arange((weeks + 1) * BUCKETS_PER_WEEK)[None, :]
    for _ in range(replicates):
        n, x = model.series(model.draw(rng, buckets))
        p0, n_base = baselines(n, x)
        z.append(
            shortfall(n, x, np.repeat(p0, BUCKETS_PER_HOUR, axis=1), np.repeat(n_base, BUCKETS_PER_HOUR, axis=1))[0, first:].T
        )
        valid.append((n[0, first:] >= model.min_count).T)
        p0s.append(p0[0])
        nbs.append(n_base[0])
        size, rate_num, rate_den = (
            size + n[0, first:].mean(axis=0),
            rate_num + x[0, first:].sum(axis=0),
            rate_den + n[0, first:].sum(axis=0),
        )
    raw, usable = np.stack(z, axis=1), np.stack(valid, axis=1)
    if scale is None:
        scale = np.array([raw[i][usable[i]].std() for i in range(raw.shape[0])])
    return Paths(raw / scale[:, None, None], usable, np.stack(p0s), np.stack(nbs), size / replicates, rate_num / rate_den, scale)


def design_k(model: ShopModel, paths: Paths) -> np.ndarray:
    return np.array(
        [allowance(m.target_drop, paths.typical_n[i], paths.mean_rate[i]) / paths.scale[i] for i, m in enumerate(model.monitors)]
    )


def count_alarms(paths: Paths, k: np.ndarray, h: np.ndarray) -> np.ndarray:
    """Alarms of each monitor in each path: (monitors, replicates)."""
    monitors, replicates, buckets = paths.z.shape
    alarms, _ = run_cusum(
        paths.z.reshape(-1, buckets), paths.valid.reshape(-1, buckets), np.repeat(k, replicates), np.repeat(h, replicates)
    )
    return alarms.reshape(monitors, replicates)


def solve_thresholds(
    paths: Paths, k: np.ndarray, target: float, iterations: int = 14, low: float = 1.0, high: float = 30.0
) -> np.ndarray:
    """For each monitor the smallest h (found by halving) at which its average alarms per path are at most `target`."""
    low, high = np.full(len(k), low), np.full(len(k), high)
    for _ in range(iterations):
        middle = (low + high) / 2
        too_many = count_alarms(paths, k, middle).mean(axis=1) > target
        low, high = np.where(too_many, middle, low), np.where(too_many, high, middle)
    return high


# ---------------------------------------------------------------------------------------------------------------- delays
def detection_delays(
    model: ShopModel, rng: np.random.Generator, paths: Paths, k: np.ndarray, h: np.ndarray,
    kind: str, cells: np.ndarray | None, drop: float, read: list[int], runs: int,
) -> dict[int, np.ndarray]:  # fmt: skip
    """Minutes from the onset of a step drop to the alert of each monitor in `read` (inf where it never alerted in 8 hours).

    The drop multiplies the chance of `kind` ("cart", "start" or "complete") in `cells`. Each run takes a baseline from one of the
    fault-free paths at a random moment, so the baselines are as noisy as the live detector's."""
    replicate = np.arange(runs) % paths.p0.shape[0]
    onset = rng.integers(
        LIMITS.history_days * BUCKETS_PER_DAY + BURN_IN, paths.p0.shape[1] * BUCKETS_PER_HOUR - HORIZON - 1, size=runs
    )
    fraction = rng.random(runs)  # where inside the onset bucket the fault begins
    window = onset[:, None] - BURN_IN + np.arange(BURN_IN + HORIZON)[None, :]
    relative = window - onset[:, None]
    affected = np.where(relative < 0, 0.0, np.where(relative == 0, 1 - fraction[:, None], 1.0))
    where = np.ones(len(model.cells)) if cells is None else cells.astype(float)
    factor = 1 - drop * affected[..., None] * where[None, None, :]
    n, x = model.series(model.draw(rng, window, **{kind: factor}))
    block = window // BUCKETS_PER_HOUR
    z = shortfall(n, x, paths.p0[replicate[:, None], block], paths.n_base[replicate[:, None], block]) / paths.scale
    found = {}
    for i in read:
        lanes = lambda value: np.full(runs, value)  # noqa: E731
        _, first = run_cusum(z[:, :, i], n[:, :, i] >= model.min_count, lanes(k[i]), lanes(h[i]), start=lanes(BURN_IN))
        wait = LIMITS.session_window_minutes if model.monitors[i].session_attributed else 0
        minutes = (
            first + 1 - BURN_IN - fraction
        ) * LIMITS.bucket_minutes + wait  # to the end of the trigger bucket, and its wait
        found[i] = np.where(first >= 0, minutes, np.inf)
    return found


def summarise(minutes: np.ndarray) -> dict[str, float]:
    """Median and 90th percentile in minutes (nearest rank; never alerting counts as infinite), and the share that alerted."""
    ranked = np.sort(minutes)
    return {
        "median": float(ranked[(len(ranked) - 1) // 2]),
        "p90": float(ranked[int(np.ceil(0.9 * len(ranked))) - 1]),
        "detected": float(np.isfinite(minutes).mean()),
    }


def own_fault(model: ShopModel, index: int) -> tuple[str, np.ndarray | None]:
    """The fault a monitor is the right one to find: the cart chance in its own cells, or the stage's own chance."""
    monitor = model.monitors[index]
    return {"checkout_start": ("start", None), "checkout_completion": ("complete", None)}.get(
        monitor.metric, ("cart", model.masks[index] > 0)
    )


# ----------------------------------------------------------------------------------------------------------------- the run
def tune(
    spec: Spec, weeks: int = 12, replicates: int = 24, runs: int = 300, seed: int = 7, out: Callable[[str], None] = print
) -> Result:
    detector = spec.thresholds.detector
    model, rng = ShopModel(spec), np.random.default_rng(seed)
    names = [m.name for m in model.monitors]
    out(f"Simulating {replicates} fault-free paths of {weeks} weeks ...")
    paths = simulate_paths(model, rng, weeks, replicates)
    k = design_k(model, paths)
    target = weeks / detector.weeks_between_false_alarms  # alarms per monitor per path
    budget = (detector.false_alarm_budget_min, detector.false_alarm_budget_max)
    for attempt in range(MAX_TIGHTENINGS + 1):
        out(f"Solving h for each monitor (target {target:.2f} alarms per {weeks} weeks) ...")
        h = solve_thresholds(paths, k, target)
        fresh = simulate_paths(model, rng, weeks, replicates, scale=paths.scale)
        per_path = count_alarms(fresh, k, h)  # (monitors, paths)
        totals = per_path.sum(axis=0)
        out(f"  fresh paths: median {np.median(totals):.1f}, mean {totals.mean():.1f} alarms (budget {budget[0]} to {budget[1]})")
        if totals.mean() <= budget[1] or attempt == MAX_TIGHTENINGS:
            break
        target *= 0.8  # the monitors share sessions but add up: tighten and solve again
    out("Measuring detection delays ...")
    delays = {}
    for i, name in enumerate(names):
        kind, cells = own_fault(model, i)
        delays[name] = {
            drop: summarise(detection_delays(model, rng, paths, k, h, kind, cells, drop, [i], runs)[i]) for drop in DROPS
        }
    slice_only = []
    for name, drop in SLICE_ONLY:
        i, shop = names.index(name), names.index("all")
        found = detection_delays(model, rng, paths, k, h, "cart", model.masks[i] > 0, drop, [i, shop], runs)
        slice_only.append(
            {"slice": name, "drop": drop, "slice_monitor": summarise(found[i]), "shop_monitor": summarise(found[shop])}
        )
    settings = {
        "weeks": weeks,
        "replicates": replicates,
        "runs": runs,
        "seed": seed,
        "target_alarms_per_monitor": round(target, 4),
    }
    return Result(
        names,
        k,
        h,
        paths.scale,
        paths.typical_n,
        paths.mean_rate,
        per_path.mean(axis=1),
        totals,
        budget,
        delays,
        slice_only,
        settings,
    )
