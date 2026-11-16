"""Continue the REAL simulation from the end of a backfilled history, with one incident injected through the real operator.

The history is twelve fault-free days. From its last minute the shop is simulated on for a few hours, the incident (if any)
starting at a chosen moment, and the new minutes are written into a copy of the telemetry that the detector can then read: the
same files a live shop would leave, made in seconds. The simulator, the faults and the operator are the real ones.
"""

import sqlite3
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from rca.core.clock import FakeClock
from rca.core.ranking import Catalog
from rca.core.spec import load_spec
from rca.detector.cusum import shortfall_z
from rca.detector.data import monitor_series, read_table
from rca.detector.engine import Detector
from rca.shop.operator import Operator
from rca.shop.world import World
from rca.simulator import behaviour
from rca.simulator.backfill import Backfill
from rca.simulator.timeline import simulate_range
from rca.telemetry.aggregates import Aggregates
from rca.telemetry.schema import METRICS_SCHEMA

KEEP_DAYS = 10  # a week of baseline and the two days the detector replays


class Continuation:
    def __init__(self, history_folder: Path):
        self.folder, self.spec = history_folder, load_spec()
        catalog = Catalog(history_folder / "catalog.db")
        self.engine = Backfill(self.spec, catalog, behaviour.build_baseline(self.spec, catalog), [], 1.0)

    def run(self, workdir: Path, start: datetime, label: str | None, minutes_in: float, hours: float, seed: int) -> Path:
        """A telemetry database with the history up to `start`, then `hours` more simulated hours; the incident `label` (if any)
        is injected `minutes_in` minutes after `start`. `start` is naive UTC and must be on a bucket boundary."""
        path = workdir / f"continued-{label}-{minutes_in}-{seed}.db"
        db = sqlite3.connect(path)
        db.executescript(METRICS_SCHEMA)
        db.execute("ATTACH DATABASE ? AS history", (str(self.folder / "telemetry.db"),))
        first, now_key = (start - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%dT%H:%M"), start.strftime("%Y-%m-%dT%H:%M")
        # All of the history, including the few minutes after `start` that the sessions begun before it spill into: dropping those
        # would leave the first minutes of the continuation short of the orders those sessions place, and the detector would
        # rightly say so.
        db.execute("INSERT INTO minute_agg SELECT * FROM history.minute_agg WHERE minute >= ?", (first,))
        db.commit()
        db.execute("DETACH DATABASE history")
        clock = FakeClock(start.replace(tzinfo=UTC))
        with tempfile.TemporaryDirectory() as scratch:
            world = World(Path(scratch), self.spec, clock, self.folder / "catalog.db")
            try:
                sink, end = Aggregates(), (start + timedelta(hours=hours)).replace(tzinfo=UTC)
                sink.load(db, now_key)  # carry on counting, as the live recorder does after a restart
                operator = Operator.scratch(world, Path(scratch)) if label else None
                incident = operator.incident(label) if label else None
                at = (start + timedelta(minutes=minutes_in)).replace(tzinfo=UTC)
                simulate_range(self.engine, world, end, seed, sink, operator, incident, at)
            finally:
                world.close()
        sink.flush(db)
        db.commit()
        db.close()
        return path


def bucket_z(detector: Detector, monitor_name: str, bucket_start: datetime) -> float:
    """The shortfall score of one monitor in one bucket against the baseline for it (positive: fewer than expected)."""
    monitor = next(m for m in detector.monitors if m.name == monitor_name)
    table = read_table(detector.db, bucket_start, bucket_start + timedelta(minutes=5), detector.cell_index)
    n, x = monitor_series(table.counts, monitor, detector.masks[monitor_name])
    rate = detector.baselines.rates_at(bucket_start)[monitor_name]
    return shortfall_z(float(n[0]), float(x[0]), rate.p0, rate.n_base)
