"""Stream S2 helper: the REAL simulator and operator with a scripted incident injected, and *everything the shop would publish*.

`live_fault.Continuation` keeps only the minute counts. The verdict engine also needs the change log, the ranker versions, the
hourly availability and price snapshots and the data quirks, so this builder runs the same simulation but copies those too.
What the backfill engine cannot make (route-labelled payment attempts, promo-code errors, fee observations, text artifacts of the
live shop) stays absent: those signals are then *unavailable*, which is exactly what the verdict engine must handle (never zero).
All of it is synthetic data from the simulator.
"""

import shutil
import sqlite3
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from live_fault import KEEP_DAYS, Continuation
from rca.agent.checklist import plan  # noqa: F401  (re-exported for the tests)
from rca.core.clock import FakeClock
from rca.core.spec import load_spec
from rca.detector.engine import Detector
from rca.detector.incidents import IncidentManager
from rca.detector.loop import DetectorLoop
from rca.detector.monitors import build_monitors
from rca.detector.store import Store
from rca.shop.operator import Operator
from rca.shop.world import World
from rca.simulator.timeline import simulate_range
from rca.telemetry.aggregates import Aggregates
from rca.telemetry.changelog import QUIRK_INVENTORY_GAP, TelemetryDb, stamp
from rca.telemetry.reader import open_read_only
from rca.telemetry.schema import METRICS_SCHEMA
from rca.tools import IncidentContext, ToolContext

T0 = datetime(2026, 1, 1)
HISTORY_TABLES = ("change_log", "config_versions", "data_quirks", "text_artifacts", "availability_hourly", "price_history")
KEYS = {
    "change_log": "id", "config_versions": "id", "text_artifacts": "id",
    "availability_hourly": "hour, category", "price_history": "hour, category",
}  # fmt: skip


@dataclass
class World_:
    data_dir: Path
    ctx: ToolContext
    incident_id: int | None
    state: str | None


def _copy_new(src: sqlite3.Connection, dst: sqlite3.Connection, table: str, since: str, time_col: str) -> None:
    columns = [row[1] for row in src.execute(f"PRAGMA table_info({table})")]
    rows = src.execute(f"SELECT * FROM {table} WHERE {time_col} >= ?", (since,)).fetchall()
    dst.executemany(f"INSERT OR IGNORE INTO {table} VALUES ({', '.join('?' * len(columns))})", rows)  # noqa: S608


def build(
    history_folder: Path, workdir: Path, label: str | None, minutes_in: float = 60, hours: float = 3, seed: int = 1
) -> Path:
    """A data folder (telemetry.db, catalog.db) with the history, then `hours` simulated hours with `label` injected."""
    lab = Continuation(history_folder)
    data = workdir / "data"
    data.mkdir(parents=True)
    shutil.copy(history_folder / "catalog.db", data / "catalog.db")
    path = data / "telemetry.db"
    telemetry = TelemetryDb(path, FakeClock(T0.replace(tzinfo=UTC)))
    telemetry.close()
    db = sqlite3.connect(path)
    first = (T0 - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%dT%H:%M")
    db.execute("ATTACH DATABASE ? AS history", (str(history_folder / "telemetry.db"),))
    for table in ("minute_agg", "lat_hist"):
        db.execute(f"INSERT INTO {table} SELECT * FROM history.{table} WHERE minute >= ?", (first,))  # noqa: S608
    db.execute("INSERT INTO item_hour SELECT * FROM history.item_hour WHERE hour >= ?", (first[:13] + ":00",))
    for table in ("availability_hourly", "price_history"):
        db.execute(f"INSERT INTO {table} SELECT * FROM history.{table} WHERE hour >= ?", (first[:13] + ":00",))  # noqa: S608
    db.execute("INSERT INTO change_log SELECT * FROM history.change_log")
    db.execute("INSERT INTO config_versions SELECT * FROM history.config_versions")
    db.execute("INSERT INTO text_artifacts SELECT * FROM history.text_artifacts")
    db.commit()
    db.execute("DETACH DATABASE history")
    clock = FakeClock(T0.replace(tzinfo=UTC))
    with tempfile.TemporaryDirectory() as scratch:
        world = World(Path(scratch), lab.spec, clock, history_folder / "catalog.db")
        try:
            sink, end = Aggregates(), (T0 + timedelta(hours=hours)).replace(tzinfo=UTC)
            sink.load(db, T0.strftime("%Y-%m-%dT%H:%M"))
            operator = Operator.scratch(world, Path(scratch)) if label else None
            incident = operator.incident(label) if label else None
            at = (T0 + timedelta(minutes=minutes_in)).replace(tzinfo=UTC)
            snapshots = simulate_range(lab.engine, world, end, seed, sink, operator, incident, at)
            world.telemetry.close()
            scratch_db = sqlite3.connect(Path(scratch) / "telemetry.db")
            day = (T0 - timedelta(days=1)).isoformat()
            known = {r[:5] for r in db.execute("SELECT ts, type, target, from_value, to_value FROM change_log")}
            for n, row in enumerate(
                scratch_db.execute("SELECT * FROM change_log WHERE ts >= ? ORDER BY ts, id", (day,)).fetchall()
            ):
                if row[1:6] not in known:  # the scratch world numbers its entries again from 1: renumber, keep what is new
                    db.execute("INSERT INTO change_log VALUES (?,?,?,?,?,?,?,?)", (f"CHG-S{n:05d}", *row[1:]))
            _copy_new(scratch_db, db, "config_versions", day, "ts")
            _copy_new(scratch_db, db, "text_artifacts", day, "ts")
            db.executemany("INSERT INTO data_quirks VALUES (?,?,?)", scratch_db.execute("SELECT * FROM data_quirks").fetchall())
            scratch_db.close()
        finally:
            world.close()
    sink.flush(db)
    gaps = db.execute('SELECT start, "end" FROM data_quirks WHERE kind = ?', (QUIRK_INVENTORY_GAP,)).fetchall()
    for hour, stats in snapshots:
        moment = datetime.fromisoformat(hour)
        gapped = any(
            datetime.fromisoformat(a).replace(tzinfo=None) <= moment < datetime.fromisoformat(b).replace(tzinfo=None)
            for a, b in gaps
        )
        db.executemany(
            "INSERT OR REPLACE INTO price_history VALUES (?,?,?,?)",
            [(hour, c, s["price_index"], s["promo_share"]) for c, s in stats.items()],
        )
        if not gapped:
            db.executemany(
                "INSERT OR REPLACE INTO availability_hourly VALUES (?,?,?,?)",
                [(hour, c, s["unavailable_share"], s["items_total"]) for c, s in stats.items()],
            )
    db.commit()
    db.close()
    return data


def open_incident(data: Path, as_of_minutes: int = 100) -> World_:
    """Run the real detector over the telemetry at T0 + `as_of_minutes`, and build the tool context from its first incident."""
    spec = load_spec()
    store = Store(data / "investigator.db")
    monitors = build_monitors(spec.thresholds)
    manager = IncidentManager(store, spec.shop.cells(), monitors)
    detector = Detector(open_read_only(data / "telemetry.db"), spec.thresholds, monitors, spec.shop.cells(), manager.excluded)
    clock = FakeClock(T0.replace(tzinfo=UTC) + timedelta(minutes=as_of_minutes))
    DetectorLoop(clock, detector, manager).tick()
    as_of = T0 + timedelta(minutes=as_of_minutes)
    incidents = store.incidents()
    if not incidents:
        return World_(data, ToolContext.open(data, spec, as_of), None, None)
    incident = incidents[0]
    alarms = store.alarms(incident["id"])
    slices = tuple(e["name"] for e in incident["slices"] if e["kind"] == "monitor")
    primary = min(alarms, key=lambda a: (a["alarm_time"], -a["s"], a["monitor"]))["monitor"]
    context = IncidentContext(
        onset=datetime.fromisoformat(incident["estimated_onset"]),
        trigger_bucket=datetime.fromisoformat(incident["trigger_bucket"]) if incident["trigger_bucket"] else None,
        slices=(primary, *(name for name in slices if name != primary)),
        started=datetime.fromisoformat(incident["opened_at"]),
    )
    return World_(
        data, ToolContext.open(data, spec, as_of, context, excluded=manager.excluded), incident["id"], incident["state"]
    )


_ = (METRICS_SCHEMA, Store, stamp)
