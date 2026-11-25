"""The baseline of a monitor (plan step 4, section 1): the pooled rate of the same hour of the day over the last 7 days.

That is 7 x 12 = 84 buckets. Buckets with missing data are left out, and so are buckets inside a known incident window (from its
estimated onset to one quiet period after it closed): a fault the detector already knows about must not teach it that the fault
is normal.
An earlier fault nobody noticed would still lower the baseline a little; that limit is accepted (the plan says so).
"""

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np

from rca.core.constants import LIMITS
from rca.detector.data import Cell, monitor_series, read_table
from rca.detector.monitors import Monitor

Excluded = Callable[[datetime, datetime], bool]  # does the bucket from `start` to `end` fall inside a known incident window?


@dataclass(frozen=True)
class Rate:
    p0: float
    n_base: int  # observations the rate was pooled from


class Baselines:
    def __init__(
        self,
        db: sqlite3.Connection,
        monitors: list[Monitor],
        cells: list[Cell],
        min_minutes_present: int,
        excluded: Excluded = lambda start, end: False,
        history_days: int = LIMITS.history_days,
    ):
        self.db, self.monitors, self.cells, self.excluded = db, monitors, cells, excluded
        self.min_minutes_present, self.history_days = min_minutes_present, history_days
        self.cell_index = {cell: i for i, cell in enumerate(cells)}
        self.masks = {monitor.name: monitor.mask(cells) for monitor in monitors}
        self._cache: dict[tuple[datetime, int], dict[str, Rate | None]] = {}

    def rates_at(self, bucket_start: datetime) -> dict[str, Rate | None]:
        """Use the last seven same-hour days; only missing monitors may fall back to older clean history."""
        hour = bucket_start.replace(minute=0, second=0, microsecond=0)
        if hour not in self._cache:
            if len(self._cache) > 200:
                self._cache.clear()
            rates = self._compute(hour, range(1, self.history_days + 1))
            missing = [name for name, rate in rates.items() if rate is None]
            if missing:
                # A long incident can exclude every day in the usual week. Do not use
                # incident data as baseline; look back at most one *additional* clean week.
                older = self._compute(hour, range(self.history_days + 1, 2 * self.history_days + 1))
                for name in missing:
                    rates[name] = older[name]
            self._cache[hour] = rates
        return self._cache[hour]

    def _compute(self, hour: datetime, days: range) -> dict[str, Rate | None]:
        width = timedelta(minutes=LIMITS.bucket_minutes)
        tables = [
            read_table(self.db, hour - timedelta(days=day), hour - timedelta(days=day) + timedelta(hours=1), self.cell_index)
            for day in days
        ]
        counts = np.concatenate([table.counts for table in tables])
        usable = ~np.concatenate([table.missing(self.min_minutes_present) for table in tables])
        starts = [table.bucket_start(i) for table in tables for i in range(table.size)]
        for i, start in enumerate(starts):
            usable[i] = usable[i] and not self.excluded(start, start + width)
        rates: dict[str, Rate | None] = {}
        for monitor in self.monitors:
            n, x = monitor_series(counts, monitor, self.masks[monitor.name])
            total, hits = int(n[usable].sum()), int(x[usable].sum())
            rates[monitor.name] = Rate(hits / total, total) if total and 0 < hits < total else None
        return rates
