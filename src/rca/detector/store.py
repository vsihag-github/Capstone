"""The incident store (plan step 4, section 6): `investigator.db`: incidents, their alarms, human reports and the event log.

Everything the detector decides is written here and nothing else is: after a restart the detector's own state is rebuilt from the
telemetry (it replays its last 48 hours), and the incidents, the queue and the events are simply read back. An alarm is unique on
its monitor and bucket, so a replay can never repeat one. The event log is append-only: triggers refuse to change or delete it.
Times are UTC without a zone, as everywhere else, written to the second.
"""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

STATES = ("waiting", "investigating", "reported", "closed")
OPEN_STATES = ("waiting", "investigating", "reported")
TIME_FORMAT = "%Y-%m-%dT%H:%M:%S"

SCHEMA = """
CREATE TABLE IF NOT EXISTS incidents (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  state TEXT NOT NULL CHECK (state IN ('waiting', 'investigating', 'reported', 'closed')),
  source TEXT NOT NULL CHECK (source IN ('detector', 'human')),
  opened_at TEXT NOT NULL,
  closed_at TEXT,
  estimated_onset TEXT NOT NULL,
  trigger_bucket TEXT,
  alert_time TEXT,
  related_to INTEGER REFERENCES incidents(id),
  title TEXT NOT NULL,
  metric TEXT NOT NULL,
  metrics TEXT NOT NULL,
  slices TEXT NOT NULL,
  reporter_name TEXT,
  idempotency_key TEXT UNIQUE,
  last_activity TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS incident_alarms (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  incident_id INTEGER NOT NULL REFERENCES incidents(id),
  monitor TEXT NOT NULL,
  bucket TEXT NOT NULL,
  alarm_time TEXT NOT NULL,
  s REAL NOT NULL,
  estimated_onset TEXT NOT NULL,
  UNIQUE (monitor, bucket)
);
CREATE TABLE IF NOT EXISTS reports (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  incident_id INTEGER NOT NULL REFERENCES incidents(id),
  idempotency_key TEXT NOT NULL UNIQUE,
  reporter_name TEXT NOT NULL,
  area TEXT NOT NULL,
  started_at TEXT NOT NULL,
  noticed TEXT NOT NULL,
  received_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  incident_id INTEGER REFERENCES incidents(id),
  kind TEXT NOT NULL,
  detail TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS events_are_append_only_update BEFORE UPDATE ON events
  BEGIN SELECT RAISE(ABORT, 'events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS events_are_append_only_delete BEFORE DELETE ON events
  BEGIN SELECT RAISE(ABORT, 'events are append-only'); END;
"""


def text(moment: datetime) -> str:
    return moment.strftime(TIME_FORMAT)


def moment(value: str | None) -> datetime | None:
    return None if value is None else datetime.strptime(value, TIME_FORMAT)


class Store:
    """A thin, sequential layer over the file. A connection is opened per operation (the web handlers run on several threads)."""

    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def connect(self, write: bool = False) -> Iterator[sqlite3.Connection]:
        """A connection. With `write=True` it is one transaction that takes the write lock first (`BEGIN IMMEDIATE`): what a
        grouping decision reads cannot change before it is written, even with several threads or processes, so two reports for the
        same area can never both find "no incident" and each make one. It commits on success and rolls back on an error."""
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)  # transactions are begun by hand, below
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode = WAL")
        db.execute("PRAGMA foreign_keys = ON")
        try:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            if write:
                db.execute("COMMIT")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    # ----------------------------------------------------------------------------------------------------------- events
    @staticmethod
    def log(db: sqlite3.Connection, ts: datetime, kind: str, incident_id: int | None, **detail) -> int:
        """Append an event (numbered by the database, never changed) and return its number."""
        cursor = db.execute(
            "INSERT INTO events (ts, incident_id, kind, detail) VALUES (?, ?, ?, ?)",
            (text(ts), incident_id, kind, json.dumps(detail, default=str, sort_keys=True)),
        )
        return int(cursor.lastrowid)

    def events(self, incident_id: int | None = None, after: int = 0, limit: int = 500) -> list[dict]:
        where, params = ["id > ?"], [after]
        if incident_id is not None:
            where.append("incident_id = ?")
            params.append(incident_id)
        with self.connect() as db:
            rows = db.execute(
                f"SELECT * FROM events WHERE {' AND '.join(where)} ORDER BY id LIMIT ?", [*params, limit]
            ).fetchall()  # noqa: S608
        return [{**dict(row), "detail": json.loads(row["detail"])} for row in rows]

    def latest_event_id(self, incident_id: int) -> int:
        """Unbounded event version for a selected incident (not the paginated event list)."""
        with self.connect() as db:
            return db.execute(
                "SELECT COALESCE(MAX(id), 0) FROM events WHERE incident_id=?", (incident_id,)
            ).fetchone()[0]

    # -------------------------------------------------------------------------------------------------------- incidents
    @staticmethod
    def incident(db: sqlite3.Connection, incident_id: int) -> dict | None:
        row = db.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
        if row is None:
            return None
        found = dict(row)
        found["metrics"], found["slices"] = json.loads(found["metrics"]), json.loads(found["slices"])
        return found

    def get(self, incident_id: int) -> dict | None:
        with self.connect() as db:
            return self.incident(db, incident_id)

    def incidents(self, states: tuple[str, ...] = STATES) -> list[dict]:
        marks = ", ".join("?" * len(states))
        with self.connect() as db:
            rows = db.execute(f"SELECT id FROM incidents WHERE state IN ({marks}) ORDER BY opened_at, id", states).fetchall()  # noqa: S608
            return [self.incident(db, row["id"]) for row in rows]

    def alarms(self, incident_id: int) -> list[dict]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT * FROM incident_alarms WHERE incident_id = ? ORDER BY alarm_time, id", (incident_id,)
            ).fetchall()
        return [dict(row) for row in rows]

    def reports(self, incident_id: int) -> list[dict]:
        with self.connect() as db:
            rows = db.execute("SELECT * FROM reports WHERE incident_id = ? ORDER BY received_at, id", (incident_id,)).fetchall()
        return [{**dict(row), "area": json.loads(row["area"])} for row in rows]
