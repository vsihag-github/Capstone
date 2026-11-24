"""The published side of the shop (telemetry.db): the change log, config versions, data quirks and text artifacts.

Everything here is what a real operator or the investigator could see. Nothing from the sealed truth is ever written here. Step 3
builds the rest of telemetry.db (buckets, events, snapshots) around these tables. The note text of a change is free text, and is
untrusted wherever it is shown to a model or a screen.
"""

import json
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from rca.core.clock import Clock
from rca.telemetry.aggregates import Aggregates
from rca.telemetry.schema import METRICS_SCHEMA

SCHEMA = """
CREATE TABLE IF NOT EXISTS operator_episodes (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, action TEXT NOT NULL CHECK(action IN ('inject','reset'))
);
CREATE TABLE IF NOT EXISTS change_log (
  id TEXT PRIMARY KEY, ts TEXT NOT NULL, type TEXT NOT NULL, target TEXT NOT NULL, from_value TEXT, to_value TEXT,
  author TEXT NOT NULL, note TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS change_log_ts ON change_log (ts);
CREATE TABLE IF NOT EXISTS config_versions (
  id TEXT PRIMARY KEY, kind TEXT NOT NULL, ts TEXT NOT NULL, settings TEXT NOT NULL, author TEXT NOT NULL, note TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS data_quirks (kind TEXT NOT NULL, start TEXT NOT NULL, "end" TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS text_artifacts (
  id TEXT PRIMARY KEY, ts TEXT NOT NULL, kind TEXT NOT NULL, source TEXT NOT NULL, text TEXT NOT NULL
);
"""
QUIRK_CHANGE_LOG_EMPTY = "change_log_empty_window"
QUIRK_INVENTORY_GAP = "inventory_snapshot_gap"


def stamp(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


@dataclass(frozen=True)
class Change:
    id: str
    ts: str
    type: str
    target: str
    from_value: str | None
    to_value: str | None
    author: str
    note: str


class TelemetryDb:
    """The writer for the published tables. One connection, guarded by a lock (the world's handlers run on several threads)."""

    def __init__(self, path: Path, clock: Clock):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path, self.clock = path, clock
        self._lock = threading.RLock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")  # a reader in another process never blocks the writer
        self._db.execute("PRAGMA synchronous=NORMAL")
        self._db.executescript(SCHEMA + METRICS_SCHEMA)
        self._db.commit()

    def close(self) -> None:
        self._db.close()

    def record_episode(self, action: str) -> int:
        """Public demo lifecycle marker; no truth id, fault label or cause crosses the boundary."""
        if action not in ("inject", "reset"):
            raise ValueError("unknown operator episode action")
        with self._lock:
            cursor = self._db.execute("INSERT INTO operator_episodes(ts,action) VALUES (?,?)", (stamp(self.clock.now()), action))
            self._db.commit()
            return int(cursor.lastrowid)

    def last_episode(self) -> tuple[int, str, str] | None:
        with self._lock:
            return self._db.execute("SELECT id,ts,action FROM operator_episodes ORDER BY id DESC LIMIT 1").fetchone()

    # ---- the change log ------------------------------------------------------------------------------------------------------
    def publish_change(
        self,
        type: str,
        target: str,
        from_value: str | None,
        to_value: str | None,
        author: str,
        note: str,
        ts: datetime | None = None,
        from_fault: bool = False,
    ) -> str | None:
        """Write a change-log row and return its id.

        A change that comes from an injected fault is not written (and None comes back) if a "change log is empty" quirk
        covers its time: that is how the evidence-missing incident hides it."""
        moment = ts or self.clock.now()
        with self._lock:
            if from_fault and self.quirk_covers(QUIRK_CHANGE_LOG_EMPTY, moment):
                return None
            count = self._db.execute("SELECT COUNT(*) FROM change_log").fetchone()[0]
            change_id = f"CHG-{count + 1:06d}"
            self._db.execute(
                "INSERT INTO change_log VALUES (?,?,?,?,?,?,?,?)",
                (change_id, stamp(moment), type, target, from_value, to_value, author, note),
            )
            self._db.commit()
        return change_id

    def changes(self, types: list[str] | None = None) -> list[Change]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM change_log ORDER BY ts, id").fetchall()
        found = [Change(*row) for row in rows]
        return [c for c in found if types is None or c.type in types]

    def change(self, change_id: str) -> Change | None:
        with self._lock:
            row = self._db.execute("SELECT * FROM change_log WHERE id = ?", (change_id,)).fetchone()
        return Change(*row) if row else None

    # ---- config versions (so config_diff can compare two) -------------------------------------------------------------------
    def publish_config_version(
        self, version_id: str, kind: str, settings: dict, author: str, note: str, ts: datetime | None = None
    ):
        with self._lock:
            self._db.execute(
                "INSERT OR REPLACE INTO config_versions VALUES (?,?,?,?,?,?)",
                (version_id, kind, stamp(ts or self.clock.now()), json.dumps(settings, sort_keys=True), author, note),
            )
            self._db.commit()

    def config_version(self, version_id: str) -> dict | None:
        with self._lock:
            row = self._db.execute("SELECT settings FROM config_versions WHERE id = ?", (version_id,)).fetchone()
        return json.loads(row[0]) if row else None

    # ---- data quirks: problems with the data on purpose --------------------------------------------------------------------
    def add_quirk(self, kind: str, start: datetime, end: datetime) -> None:
        with self._lock:
            self._db.execute("INSERT INTO data_quirks VALUES (?,?,?)", (kind, stamp(start), stamp(end)))
            self._db.commit()

    def quirks(self, kind: str | None = None) -> list[tuple[str, str, str]]:
        with self._lock:
            rows = self._db.execute('SELECT kind, start, "end" FROM data_quirks ORDER BY start').fetchall()
        return [r for r in rows if kind is None or r[0] == kind]

    def quirk_covers(self, kind: str, moment: datetime) -> bool:
        at = stamp(moment)
        return any(start <= at < end for _, start, end in self.quirks(kind))

    # ---- text artifacts: published to the readers, never with their group or cause ---------------------------------------------
    def publish_artifact(self, artifact_id: str, ts: datetime, kind: str, source: str, text: str) -> None:
        with self._lock:
            self._db.execute(
                "INSERT OR REPLACE INTO text_artifacts VALUES (?,?,?,?,?)", (artifact_id, stamp(ts), kind, source, text)
            )
            self._db.commit()

    def artifacts(self) -> list[tuple]:
        with self._lock:
            return self._db.execute("SELECT * FROM text_artifacts ORDER BY ts, id").fetchall()

    # ---- the metric tables ---------------------------------------------------------------------------------------------------
    def flush_aggregates(self, aggregates: Aggregates, flushed_at: datetime | None = None) -> int:
        """Write the counts held in memory and note when. Returns the number of rows written."""
        with self._lock:
            written = aggregates.flush(self._db)
            self._db.execute(
                "INSERT OR REPLACE INTO ingest_status VALUES ('last_flush', ?)", (stamp(flushed_at or self.clock.now()),)
            )
            self._db.commit()
        return written

    def set_meta(self, key: str, value: str) -> None:
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, value))
            self._db.commit()

    def meta(self, key: str) -> str | None:
        with self._lock:
            row = self._db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def add_checkout_observations(self, rows: list[tuple[str, str, str, int]]) -> None:
        """Publish count-only event dimensions; no session ids, cart contents or payment details leave the shop."""
        with self._lock:
            self._db.executemany(
                "INSERT INTO checkout_observations VALUES (?,?,?,?) "
                "ON CONFLICT (minute, metric, dimension) DO UPDATE SET n = n + excluded.n",
                rows,
            )
            self._db.commit()

    def add_logs(self, rows: list[tuple[str, str, str, str]]) -> None:
        """Sampled log lines: (ts, level, service, message)."""
        with self._lock:
            self._db.executemany("INSERT INTO logs_sample VALUES (?,?,?,?)", rows)
            self._db.commit()

    def write_hourly(self, hour: str, stats: dict[str, dict[str, float]], with_availability: bool = True) -> None:
        """The hourly snapshot of availability and prices. An inventory gap quirk is a missing row, not a wrong one."""
        with self._lock:
            if with_availability:
                self._db.executemany(
                    "INSERT OR REPLACE INTO availability_hourly VALUES (?,?,?,?)",
                    [(hour, c, s["unavailable_share"], s["items_total"]) for c, s in stats.items()],
                )
            self._db.executemany(
                "INSERT OR REPLACE INTO price_history VALUES (?,?,?,?)",
                [(hour, c, s["price_index"], s["promo_share"]) for c, s in stats.items()],
            )
            self._db.execute("INSERT OR REPLACE INTO ingest_status VALUES ('last_snapshot_hour', ?)", (hour,))
            self._db.commit()

    def ingest_value(self, key: str) -> str | None:
        with self._lock:
            row = self._db.execute("SELECT value FROM ingest_status WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def load_aggregates(self, aggregates: Aggregates, since_minute: str) -> None:
        with self._lock:
            aggregates.load(self._db, since_minute)
