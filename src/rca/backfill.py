"""`rca backfill`: the seven days of history before the live run (plan step 3).

The history is simulated, not replayed: the same shopper behaviour as the live path, vectorised, with a simulated clock. It
ends at the start of the current minute, and the live recorder picks up from the same file with no gap (it reloads the
minutes that can still change, including the few that the last shoppers' later steps spill into).
"""

import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

from rca.core.clock import Clock, RealClock
from rca.core.spec import load_spec
from rca.shop.world import World
from rca.simulator import behaviour
from rca.simulator.backfill import Backfill, segment_from_world
from rca.simulator.history import write_background_changes
from rca.telemetry.aggregates import Aggregates
from rca.telemetry.reader import MINUTE_FORMAT, open_read_only
from rca.telemetry.schema import minute_key

SPILL_MINUTES = 20  # a shopper's later steps never land more than this long after the hour being simulated
PROGRESS_HOURS = 24


def history_days(data_dir: Path) -> float:
    """How many days of history telemetry.db holds (0 if it has none, or does not exist)."""
    path = data_dir / "telemetry.db"
    if not path.exists():
        return 0.0
    db = open_read_only(path)
    try:
        first, last = db.execute("SELECT MIN(minute), MAX(minute) FROM minute_agg").fetchone()
    except sqlite3.OperationalError:
        return 0.0
    finally:
        db.close()
    if first is None:
        return 0.0
    return (datetime.strptime(last, MINUTE_FORMAT) - datetime.strptime(first, MINUTE_FORMAT)).total_seconds() / 86400


def run(
    data_dir: Path,
    days: float | None = None,
    seed: int | None = None,
    volume_scale: float = 1.0,
    clock: Clock | None = None,
    out=print,
) -> int:
    catalog = data_dir / "catalog.db"
    if not catalog.exists():
        print(f"rca backfill: no catalog at {catalog}. Run `rca build-catalog` first.", file=sys.stderr)
        return 1
    spec, clock = load_spec(), clock or RealClock()
    world = World(data_dir, spec, clock, catalog)
    try:
        seed = seed if seed is not None else spec.shop.telemetry.history_seed
        return _backfill(world, data_dir, days, seed, volume_scale, out)
    finally:
        world.close()


def _backfill(world: World, data_dir: Path, days: float | None, seed: int, volume_scale: float, out) -> int:
    spec, telemetry = world.spec, world.telemetry
    if history_days(data_dir) > 0:
        print(
            f"rca backfill: {data_dir / 'telemetry.db'} already has history. Delete the data folder to start again.",
            file=sys.stderr,
        )
        return 1
    if world.snapshot() != world.baseline():
        print(
            "rca backfill: the shop is not at its baseline (an incident is active or was left behind). Run `rca inject --reset`.",
            file=sys.stderr,
        )
        return 1
    end = world.clock.now().replace(second=0, microsecond=0)  # the history ends at the start of the current minute
    wanted = timedelta(days=days if days is not None else spec.shop.time.history_days)
    start = max(world.history_start, end - wanted) if days is None else end - wanted
    baseline = behaviour.build_baseline(spec, world.catalog)
    engine = Backfill(spec, world.catalog, baseline, behaviour.tracked_items(spec, world.catalog, baseline), volume_scale)
    written = write_background_changes(world, start, end)
    out(f"History {start:%Y-%m-%d %H:%M} to {end:%Y-%m-%d %H:%M} UTC (seed {seed}); {written} routine changes logged.")

    sink, done = Aggregates(), {"hours": 0}

    def after_each_hour(stop: datetime) -> None:
        telemetry.flush_aggregates(sink, stop)
        sink.evict_before(minute_key(stop - timedelta(minutes=SPILL_MINUTES)))
        done["hours"] += 1
        if done["hours"] % PROGRESS_HOURS == 0:
            out(f"  {done['hours'] / 24:.0f} of {wanted.total_seconds() / 86400:.0f} days done")

    snapshots = engine.run([segment_from_world(world, start, end)], seed, sink, after_each_hour)
    for hour, stats in snapshots:
        telemetry.write_hourly(hour, stats)
    telemetry.flush_aggregates(sink, end)  # all that is left, including the minutes after `end` the last shoppers spill into
    for key, value in (
        ("seed", seed),
        ("history_start", start.isoformat()),
        ("history_end", end.isoformat()),
        ("volume_scale", volume_scale),
    ):
        telemetry.set_meta(key, str(value))
    out(f"Done: {history_days(data_dir):.1f} days of history. Check it with `rca kpi`.")
    return 0


def run_if_needed(data_dir: Path, out=print) -> int:
    """`rca start --backfill-if-needed`: backfill when telemetry.db has less than the history days; 0 if nothing was needed."""
    needed = load_spec().shop.time.history_days
    if history_days(data_dir) >= needed - 1 / 24:  # a whole history, give or take an hour
        return 0
    if history_days(data_dir) > 0:
        out("telemetry.db has only part of the history; delete the data folder and run `rca backfill` to rebuild it.")
        return 0
    return run(data_dir, out=out)
