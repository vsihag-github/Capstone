"""Reading buckets for the detector (plan step 4, section 1): per 5-minute bucket and cell, straight from `minute_agg`.

SQLite does the bucketing and the summing, so a week of baseline is a few thousand rows rather than half a million.
Finality is not
decided here: callers use `rca.telemetry.reader` (`settling_minutes`, `final_at`, `is_final`), the one place everything shares.
"""

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import numpy as np

from rca.core.constants import LIMITS
from rca.detector.monitors import Monitor
from rca.telemetry.schema import MINUTE_FIELDS

FIELD = {name: i for i, name in enumerate(MINUTE_FIELDS)}
Cell = tuple[str, str, str]  # query type, category, device


def epoch_minutes(moment: datetime) -> int:
    return int(moment.replace(tzinfo=UTC).timestamp()) // 60


def monitor_series(counts: np.ndarray, monitor: Monitor, mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(n, x) per bucket of a `counts[bucket, cell, field]` array: the monitor's denominator and numerator over its cells."""
    picked = counts[:, mask, :]
    return picked[:, :, FIELD[monitor.denominator]].sum(axis=1), picked[:, :, FIELD[monitor.numerator]].sum(axis=1)


@dataclass(frozen=True)
class Table:
    """The counts of consecutive buckets, `counts[bucket, cell, field]`, and how many minutes of each have any row at all."""

    start: datetime
    bucket_minutes: int
    present: np.ndarray  # minutes with a row for any cell (the whole shop), per bucket
    counts: np.ndarray

    @property
    def size(self) -> int:
        return len(self.present)

    def bucket_start(self, index: int) -> datetime:
        return self.start + timedelta(minutes=self.bucket_minutes * index)

    def missing(self, min_minutes_present: int) -> np.ndarray:
        """Buckets with too few minutes of data to be trusted: "unknown", never zero."""
        return self.present < min_minutes_present

    def series(self, monitor: Monitor, mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(n, x) per bucket: the monitor's denominator and numerator, summed over the cells it covers."""
        return monitor_series(self.counts, monitor, mask)


def read_table(
    db: sqlite3.Connection,
    start: datetime,
    end: datetime,
    cell_index: dict[Cell, int],
    bucket_minutes: int = LIMITS.bucket_minutes,
) -> Table:
    """Whole buckets from `start` up to `end`. Both must sit on bucket boundaries: a bucket is a fixed slot of the clock."""
    if start.minute % bucket_minutes or start.second or end.minute % bucket_minutes or end.second:
        raise ValueError(f"buckets start on multiples of {bucket_minutes} minutes, not at {start} to {end}")
    first = epoch_minutes(start) // bucket_minutes
    size = (epoch_minutes(end) - epoch_minutes(start)) // bucket_minutes
    counts = np.zeros((size, len(cell_index), len(MINUTE_FIELDS)), dtype=np.int64)
    present = np.zeros(size, dtype=np.int64)
    low, high = start.strftime("%Y-%m-%dT%H:%M"), end.strftime("%Y-%m-%dT%H:%M")
    bucket = f"CAST(strftime('%s', minute) AS INTEGER) / {60 * bucket_minutes}"
    sums = ", ".join(f"SUM({field})" for field in MINUTE_FIELDS)
    for slot, minutes in db.execute(  # noqa: S608
        f"SELECT {bucket}, COUNT(DISTINCT minute) FROM minute_agg WHERE minute >= ? AND minute < ? GROUP BY 1", (low, high)
    ):
        present[slot - first] = minutes
    rows = db.execute(  # noqa: S608
        f"SELECT {bucket}, qtype, category, device, {sums} FROM minute_agg WHERE minute >= ? AND minute < ? GROUP BY 1, 2, 3, 4",
        (low, high),
    )
    for slot, qtype, category, device, *values in rows:
        counts[slot - first, cell_index[(qtype, category, device)]] = values
    return Table(start, bucket_minutes, present, counts)


def first_minute(db: sqlite3.Connection) -> datetime | None:
    """When the data begins (None for an empty database)."""
    (text,) = db.execute("SELECT MIN(minute) FROM minute_agg").fetchone()
    return None if text is None else datetime.strptime(text, "%Y-%m-%dT%H:%M")
