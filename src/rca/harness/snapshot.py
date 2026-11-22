"""Rebuild the world of one gold incident from its spec and seed, in a throwaway folder (task T2; `eval-generate`).

A world is: twelve fault-free days of shared history (made once from the shop's fixed history seed), then three more simulated
hours in which the incident is injected one hour in through the REAL operator, the detector's incident context read from the
resulting telemetry, and the scenario card. Nothing is stored except the spec, the seed and the truth: the databases are rebuilt on demand
and deleted after use. The same spec and seed give the same telemetry, byte for byte (`world_digest` proves it).

`python -m rca.harness.snapshot GD-01 [--keep DIR]` rebuilds one world and prints its digest and the incidents the detector raised.
"""

import argparse
import hashlib
import shutil
import sqlite3
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from rca import backfill
from rca.core.clock import FakeClock
from rca.core.ranking import Catalog
from rca.core.spec import Spec, load_spec
from rca.detector.engine import Detector
from rca.detector.incidents import IncidentManager
from rca.detector.loop import DetectorLoop
from rca.detector.monitors import build_monitors
from rca.detector.store import Store
from rca.harness.generate import GoldSpec
from rca.shop.catalog import build_catalog
from rca.shop.operator import Operator
from rca.shop.world import World
from rca.simulator import behaviour
from rca.simulator.backfill import Backfill
from rca.simulator.timeline import simulate_range
from rca.telemetry.aggregates import Aggregates
from rca.telemetry.reader import open_read_only
from rca.telemetry.schema import minute_key

HISTORY_DAYS = 12  # fault-free days before the incident (as the detector tests)
HOURS, FAULT_HOUR = 3, 1  # simulated hours after the history, and when the incident starts inside them


@dataclass
class BuiltWorld:
    folder: Path
    gold: GoldSpec
    spec: Spec
    start: object  # the fake clock's start (UTC, naive in the telemetry)
    end: object
    incidents: list[dict]  # the detector's incident rows (its incident context)
    alarms: dict[int, list[dict]]
    digest: str

    @property
    def telemetry_path(self) -> Path:
        return self.folder / "telemetry.db"


def build_base(folder: Path, spec: Spec | None = None, days: int = HISTORY_DAYS) -> Path:
    """The shared fault-free history (catalog + twelve days), deterministic in the spec's seeds. About 40 s, 145 MB: reuse it."""
    spec = spec or load_spec()
    folder.mkdir(parents=True, exist_ok=True)
    build_catalog(spec, folder / "catalog.db")
    if backfill.run(folder, days=days, clock=FakeClock(), out=lambda *_: None) != 0:
        raise RuntimeError("the base history could not be built")
    return folder


def world_digest(folder: Path) -> str:
    """SHA-256 over a canonical dump of telemetry.db (counts, change log, artifacts, hourly stats): equal for equal worlds."""
    db = sqlite3.connect(folder / "telemetry.db")
    try:
        digest = hashlib.sha256()
        for table in sorted(r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")):
            digest.update(table.encode())
            columns = len(db.execute(f"PRAGMA table_info({table})").fetchall())
            order = ", ".join(str(i + 1) for i in range(columns))
            for row in db.execute(f"SELECT * FROM {table} ORDER BY {order}"):  # noqa: S608  a table name read from sqlite_master
                digest.update(repr(row).encode())
        return digest.hexdigest()
    finally:
        db.close()


def build_world(gold: GoldSpec, base: Path, work: Path, spec: Spec | None = None) -> BuiltWorld:
    """The world of `gold` in `work` (created; must not exist), made from a copy of the shared history `base`."""
    spec = spec or load_spec()
    if work.exists():
        raise FileExistsError(work)
    shutil.copytree(base, work)
    clock = FakeClock()
    start = clock.now()
    end = start + timedelta(hours=HOURS)
    catalog = Catalog(work / "catalog.db")
    baseline = behaviour.build_baseline(spec, catalog)
    engine = Backfill(spec, catalog, baseline, behaviour.tracked_items(spec, catalog, baseline), 1.0)
    sink = Aggregates()
    db = sqlite3.connect(work / "telemetry.db")
    sink.load(db, minute_key(start.replace(tzinfo=None)))  # carry on counting, as the live recorder does after a restart
    db.close()
    world = World(work, spec, clock, work / "catalog.db")
    try:
        operator = Operator.scratch(world, work)
        at = start + timedelta(hours=FAULT_HOUR)
        snapshots = simulate_range(engine, world, end, gold.seed, sink, operator, gold.incident, at)
        for hour, stats in snapshots:
            world.telemetry.write_hourly(hour, stats)
        world.telemetry.flush_aggregates(sink, end)
    finally:
        world.close()
    incidents, alarms = detect(work, spec, end)
    return BuiltWorld(work, gold, spec, start, end, incidents, alarms, world_digest(work))


def detect(folder: Path, spec: Spec, now) -> tuple[list[dict], dict[int, list[dict]]]:
    """Run the real detector loop once over the world's telemetry at `now`: the incidents it raised, with their alarms."""
    monitors, cells = build_monitors(spec.thresholds), spec.shop.cells()
    manager = IncidentManager(Store(folder / "investigator.db"), cells, monitors)
    detector = Detector(open_read_only(folder / "telemetry.db"), spec.thresholds, monitors, cells, manager.excluded)
    DetectorLoop(FakeClock(now), detector, manager).tick()
    found = manager.store.incidents()
    return found, {i["id"]: manager.store.alarms(i["id"]) for i in found}


@contextmanager
def throwaway(gold: GoldSpec, base: Path, spec: Spec | None = None) -> Iterator[BuiltWorld]:
    """Build the world in a temporary folder, hand it over, delete it afterwards (the databases are never kept)."""
    with tempfile.TemporaryDirectory(prefix=f"rca-gold-{gold.id}-") as parent:
        yield build_world(gold, base, Path(parent) / "world", spec)


def main(argv: list[str] | None = None) -> int:
    from rca.harness.generate import generate

    parser = argparse.ArgumentParser(
        prog="rca eval-generate", description="Rebuild the world of one gold incident and print its digest"
    )
    parser.add_argument("id", help="a gold incident id, for example GD-01 or GH-07")
    parser.add_argument("--base", type=Path, help="a ready base history folder (made in a temporary folder if omitted)")
    parser.add_argument("--keep", type=Path, help="keep the rebuilt world in this (new) folder instead of deleting it")
    args = parser.parse_args(argv)
    spec = load_spec()
    gold = next((g for split in ("dev", "heldout") for g in generate(spec, split) if g.id == args.id), None)
    if gold is None:
        print(f"unknown gold incident {args.id}")
        return 2
    with tempfile.TemporaryDirectory(prefix="rca-base-") as tmp:
        base = args.base or build_base(Path(tmp) / "base", spec)
        if args.keep:
            built = build_world(gold, base, args.keep, spec)
        else:
            with throwaway(gold, base, spec) as built:
                _report(built)
            return 0
        _report(built)
    return 0


def _report(built: BuiltWorld) -> None:
    print(f"{built.gold.id} ({built.gold.family}) digest {built.digest}")
    for incident in built.incidents:
        print(
            f"  detector incident {incident['id']}: {incident['metric']} opened {incident['opened_at']} state {incident['state']}"
        )
    if not built.incidents:
        print("  the detector raised no incident")


if __name__ == "__main__":
    raise SystemExit(main())
