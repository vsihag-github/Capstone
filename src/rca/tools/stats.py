"""Comparing a window with its baseline (plan step 5): the same pooled same-hour 7-day rate and variance the detector uses.

A window is compared with what the baseline predicts for exactly the buckets it holds, hour by hour, so a window that crosses
an hour is not compared with one hour's rate. The test accounts for the baseline being an estimate itself (as `shortfall_z`
does). Only the adverse direction is tested: a "p-value" here is the chance of a fall at least this big if nothing had changed.
"""

import math
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

import numpy as np

from rca.core.constants import LIMITS
from rca.detector.baseline import Baselines
from rca.detector.data import FIELD, Table, read_table
from rca.detector.monitors import Monitor
from rca.telemetry.schema import MINUTE_FIELDS
from rca.tools.base import ToolContext

RATES = {  # rate -> (what is counted, out of what, counted per session and so final five minutes after its bucket closes)
    "kpi": ("sess_atc", "sess_started", True),
    "click_share": ("sess_click", "sess_started", True),
    "cart_per_click": ("sess_atc", "sess_click", True),
    "checkout_start": ("ev_checkout_starts", "ev_carts", False),
    "checkout_completion": ("ev_orders", "ev_checkout_starts", False),
}


def rate_monitor(where: tuple[tuple[str, str], ...], rate: str, label: str) -> Monitor:
    """A monitor-shaped description of one rate over one slice, so the detector's baseline code can serve it."""
    numerator, denominator, session = RATES[rate]
    return Monitor(f"{label}|{rate}", rate, where, numerator, denominator, session, 0.0)


def make_baselines(ctx: ToolContext, monitors: list[Monitor]) -> Baselines:
    return Baselines(ctx.telemetry, monitors, ctx.cells, ctx.spec.thresholds.gap_rules.min_minutes_present, ctx.excluded)


def read_window(ctx: ToolContext, start: datetime, end: datetime) -> Table:
    return read_table(ctx.telemetry, start, end, {cell: i for i, cell in enumerate(ctx.cells)})


@dataclass(frozen=True)
class Comparison:
    n: int  # observations (the denominator) in the usable buckets
    x: int  # of which counted
    expected: float  # counted, if the baseline rate had held
    z: float | None  # standard deviations short of the baseline (positive: fewer than expected)
    missing_buckets: int  # left out: too little data in them, unknown and never zero
    hours_without_baseline: int  # hours left out: nothing usable to compare with

    @property
    def rate(self) -> float | None:
        return self.x / self.n if self.n else None

    @property
    def expected_rate(self) -> float | None:
        return self.expected / self.n if self.n else None

    @property
    def adverse_change(self) -> float | None:
        """The relative fall against the baseline: positive when the rate is lower, negative when it is higher."""
        return (self.expected - self.x) / self.expected if self.expected > 0 else None

    @property
    def p_value(self) -> float | None:
        return None if self.z is None else 0.5 * math.erfc(self.z / math.sqrt(2))


def compare(ctx: ToolContext, baselines: Baselines, monitor: Monitor, table: Table) -> Comparison:
    """One rate over the window against the baseline of the same hours."""
    n, x = table.series(monitor, baselines.masks[monitor.name])
    missing = table.missing(ctx.spec.thresholds.gap_rules.min_minutes_present)
    hours: dict[datetime, list[int]] = {}
    for i in range(table.size):
        if not missing[i]:
            slot = hours.setdefault(table.bucket_start(i).replace(minute=0), [0, 0])
            slot[0] += int(n[i])
            slot[1] += int(x[i])
    expected = variance = 0.0
    total_n = total_x = unbased = 0
    for hour, (count, hits) in sorted(hours.items()):
        rate = baselines.rates_at(hour)[monitor.name]
        if rate is None:
            unbased += 1
            continue
        expected += count * rate.p0
        variance += count * rate.p0 * (1 - rate.p0) * (1 + count / rate.n_base)
        total_n, total_x = total_n + count, total_x + hits
    z = (expected - total_x) / math.sqrt(variance) if variance > 0 else None
    return Comparison(total_n, total_x, expected, z, int(missing.sum()), unbased)


def moved(change: float | None) -> str:
    """ "down 12.3%" for a positive adverse change (a fall), "up 4.5%" for a negative one."""
    if change is None:
        return "no comparison"
    return f"down {change * 100:.1f}%" if change >= 0 else f"up {-change * 100:.1f}%"


def final_part(table: Table, buckets: int) -> Table:
    """The first `buckets` buckets of a table: the ones that are final, when the rest are still settling."""
    return replace(table, present=table.present[:buckets], counts=table.counts[:buckets])


def pooled_baseline(ctx: ToolContext, start: datetime, end: datetime, mask: np.ndarray) -> tuple[dict[str, int], int]:
    """The counts of the same clock window on each of the previous 7 days, pooled (buckets with too little data, and buckets
    inside a known incident, left out), and how many buckets that is. For what is not a monitor: timeouts, payment failures."""
    pooled = dict.fromkeys(MINUTE_FIELDS, 0)
    used = 0
    for day in range(1, LIMITS.history_days + 1):
        shift = timedelta(days=day)
        table = read_window(ctx, start - shift, end - shift)
        keep = ~table.missing(ctx.spec.thresholds.gap_rules.min_minutes_present)
        for i in range(table.size):
            if keep[i] and ctx.excluded(table.bucket_start(i), table.bucket_start(i) + timedelta(minutes=table.bucket_minutes)):
                keep[i] = False
        if keep.any():
            summed = table.counts[keep][:, mask, :].sum(axis=(0, 1))
            for field in MINUTE_FIELDS:
                pooled[field] += int(summed[FIELD[field]])
            used += int(keep.sum())
    return pooled, used


def two_proportion_p(x: int, n: int, x_base: int, n_base: int, adverse: str) -> float | None:
    """The chance of a difference at least this big, in the adverse direction ("up" or "down"), if the two rates were the same."""
    if not n or not n_base:
        return None
    pooled = (x + x_base) / (n + n_base)
    spread = math.sqrt(pooled * (1 - pooled) * (1 / n + 1 / n_base))
    if spread == 0:
        return 1.0 if x / n == x_base / n_base else 0.0
    z = (x / n - x_base / n_base) / spread
    return 0.5 * math.erfc((z if adverse == "up" else -z) / math.sqrt(2))


def totals(table: Table, mask: np.ndarray) -> dict[str, int]:
    """Every count of the table, summed over the buckets and over the cells the mask picks."""
    summed = table.counts[:, mask, :].sum(axis=(0, 1))
    return {field: int(summed[FIELD[field]]) for field in MINUTE_FIELDS}


# a count that cannot exceed another (a click needs a search), and the floor under which an event count is too thin to test
ORDER = (
    ("sess_click", "sess_started"),
    ("sess_atc", "sess_click"),
    ("ev_clicks", "ev_searches"),
    ("ev_checkout_starts", "ev_carts"),
    ("ev_orders", "ev_checkout_starts"),
)


def inconsistency(counts: dict[str, int], floor: int) -> str | None:
    """A reason if the counts contradict each other (more clicks than sessions): such a window is not to be trusted. Event counts
    thinner than `floor` are skipped, since the two sides of an event pair are counted a few minutes apart."""
    for part, whole in ORDER:
        if counts[part] > counts[whole] and (part.startswith("sess_") or counts[whole] >= floor):
            return f"{part} ({counts[part]}) exceeds {whole} ({counts[whole]})"
    if counts["ev_orders"] + counts["ev_payment_failures"] > counts["ev_checkout_starts"] >= floor:
        paid = counts["ev_orders"] + counts["ev_payment_failures"]
        return f"orders and failed payments ({paid}) exceed checkout starts ({counts['ev_checkout_starts']})"
    return None
