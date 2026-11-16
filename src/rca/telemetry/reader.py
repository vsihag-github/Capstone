"""Reading telemetry.db (plan step 3): read-only, and every question about "is this number final yet" answered in one place.

A session-attributed count of a bucket is final when `now >= bucket end + W`, an event-attributed one when the bucket closes.
Nothing is stored for this: it is worked out from the time at read. `settling_minutes` is the one definition, and `final_at`,
`is_final`, `last_final_end` and `last_final_buckets` all come from it; the detector and the tools use these and no arithmetic
of their own, so a change here changes every reader at once.
"""

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np

from rca.telemetry.schema import CELL_KEYS, LATENCY_EDGES, MINUTE_FIELDS, TIMEOUT_BIN

MINUTE_FORMAT = "%Y-%m-%dT%H:%M"


def open_read_only(path: Path | str, any_thread: bool = False) -> sqlite3.Connection:
    """A second, read-only connection: with WAL it never blocks the writer and never sees half a flush.

    `any_thread` lets a connection be used from a thread other than the one that opened it. That is safe here (SQLite serialises
    the calls and nothing is written), and it is what a web program needs, where a route may run on the loop or in a pool."""
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=not any_thread)


def naive_utc(moment: datetime) -> datetime:
    """The tables hold UTC without a zone, so a clock's aware time is brought to that form before it is compared."""
    return moment.astimezone(UTC).replace(tzinfo=None) if moment.tzinfo else moment


def settling_minutes(window_minutes: float, session_attributed: bool = True) -> float:
    """How long after a bucket closes its numbers keep changing: sessions are still finishing for W minutes (an event count is
    done when its bucket closes). The one definition of "final"."""
    return window_minutes if session_attributed else 0.0


def final_at(bucket_end: datetime, window_minutes: float, session_attributed: bool = True) -> datetime:
    """The moment a bucket's numbers stop changing: for the trigger bucket of an alert, the alert time."""
    return naive_utc(bucket_end) + timedelta(minutes=settling_minutes(window_minutes, session_attributed))


def is_final(bucket_end: datetime, now: datetime, window_minutes: float, session_attributed: bool = True) -> bool:
    """Whether a bucket's numbers can no longer change."""
    return naive_utc(now) >= final_at(bucket_end, window_minutes, session_attributed)


def last_final_end(now: datetime, bucket_minutes: int, window_minutes: float, session_attributed: bool = True) -> datetime:
    """The end of the newest bucket that is final at `now`."""
    return floor_to(naive_utc(now) - timedelta(minutes=settling_minutes(window_minutes, session_attributed)), bucket_minutes)


def _ratio(top: str, bottom: str) -> Callable[[dict[str, int]], float | None]:
    return lambda counts: counts[top] / counts[bottom] if counts[bottom] else None


# The series a reader can ask for (the detector's monitors of step 4 are built on these).
SERIES: dict[str, Callable[[dict[str, int]], float | None]] = {
    "sessions": lambda counts: float(counts["sess_started"]),
    "kpi": _ratio("sess_atc", "sess_started"),
    "click_share": _ratio("sess_click", "sess_started"),
    "cart_per_click": _ratio("sess_atc", "sess_click"),
    "timeout_rate": _ratio("ev_timeouts", "ev_searches"),
    "checkout_start_rate": _ratio("ev_checkout_starts", "ev_carts"),
    "checkout_completion_rate": _ratio("ev_orders", "ev_checkout_starts"),
}


@dataclass(frozen=True)
class Bucket:
    start: datetime
    end: datetime
    counts: dict[str, int]

    def value(self, series: str) -> float | None:
        return SERIES[series](self.counts)


def parse_minute(text: str) -> datetime:
    return datetime.strptime(text, MINUTE_FORMAT)


def buckets(
    db: sqlite3.Connection, start: datetime, end: datetime, bucket_minutes: int, cell: dict[str, str] | None = None
) -> list[Bucket]:
    """Whole buckets from `start` (which must sit on a bucket boundary) up to `end`, summed over the cells that match `cell`."""
    where, params = ["minute >= ?", "minute < ?"], [start.strftime(MINUTE_FORMAT), end.strftime(MINUTE_FORMAT)]
    for key, value in (cell or {}).items():
        assert key in CELL_KEYS, key
        where.append(f"{key} = ?")
        params.append(value)
    sums = ", ".join(f"SUM({f})" for f in MINUTE_FIELDS)
    rows = db.execute(f"SELECT minute, {sums} FROM minute_agg WHERE {' AND '.join(where)} GROUP BY minute", params)  # noqa: S608
    width = timedelta(minutes=bucket_minutes)
    out = {start + i * width: dict.fromkeys(MINUTE_FIELDS, 0) for i in range(int((end - start) / width))}
    for minute, *values in rows:
        moment = parse_minute(minute)
        slot = start + ((moment - start) // width) * width
        for field, value in zip(MINUTE_FIELDS, values, strict=True):
            out[slot][field] += value or 0
    return [Bucket(slot, slot + width, counts) for slot, counts in sorted(out.items())]


def floor_to(moment: datetime, minutes: int) -> datetime:
    moment = moment.replace(second=0, microsecond=0)
    return moment - timedelta(minutes=moment.minute % minutes)


def last_final_buckets(
    db: sqlite3.Connection, now: datetime, count: int, bucket_minutes: int, window_minutes: float
) -> list[Bucket]:
    """The last `count` buckets whose session-attributed numbers are final at `now`."""
    last_end = last_final_end(now, bucket_minutes, window_minutes)
    return buckets(db, last_end - timedelta(minutes=bucket_minutes * count), last_end, bucket_minutes)


def snapshot(source: Path | str, destination: Path | str, as_of: datetime) -> None:
    """A consistent copy of the file (SQLite's online backup, safe while the world writes) that remembers its own time."""
    src, dst = open_read_only(source), sqlite3.connect(destination)
    try:
        src.backup(dst)
        dst.execute("INSERT OR REPLACE INTO meta VALUES ('as_of', ?)", (naive_utc(as_of).isoformat(timespec="seconds"),))
        dst.commit()
    finally:
        src.close()
        dst.close()


def histogram_quantiles(counts: list[int], quantiles: list[float], timeout_ms: float) -> list[float | None]:
    """Response-time quantiles (ms) from the 24 bins and the timeout bin, by interpolating inside the bin (in log time, as the
    bins are log-spaced). A quantile that falls among the timeouts is the timeout itself; no searches at all gives None."""
    bins = np.zeros(TIMEOUT_BIN + 1)
    bins[: len(counts)] = counts
    total = bins.sum()
    if not total:
        return [None] * len(quantiles)
    ends = np.cumsum(bins)
    out = []
    for q in quantiles:
        target = q * total
        index = int(np.searchsorted(ends, target, side="left"))
        if index >= TIMEOUT_BIN:
            out.append(timeout_ms)
            continue
        before = ends[index - 1] if index else 0.0
        inside = (target - before) / bins[index] if bins[index] else 0.0
        low, high = np.log(LATENCY_EDGES[index]), np.log(LATENCY_EDGES[index + 1])
        out.append(float(np.exp(low + inside * (high - low))))
    return out
