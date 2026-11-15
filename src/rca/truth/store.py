"""The sealed truth (truth.db): which faults were injected, when, and what each artifact was meant to show (plan step 2).

Nothing the investigator can reach may import this package. Only the operator (`rca.shop.operator`, built by `rca.shop.app`) and,
from step 11, the scorer (`rca.harness.scoring`) do; a test enforces it, and no route of the investigator-facing APIs returns a
row of it. It is a different database file from the published telemetry on purpose: a bug in one query cannot join the two.
"""

import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from rca.telemetry.changelog import stamp

SCHEMA = """
CREATE TABLE IF NOT EXISTS incidents (
  id TEXT PRIMARY KEY, label TEXT NOT NULL, kind TEXT NOT NULL, causes TEXT NOT NULL, slices TEXT NOT NULL,
  magnitude REAL NOT NULL,
  fingerprint TEXT NOT NULL, set_name TEXT NOT NULL, started TEXT NOT NULL, ended TEXT
);
CREATE TABLE IF NOT EXISTS injections (
  id INTEGER PRIMARY KEY AUTOINCREMENT, incident_id TEXT NOT NULL, knob TEXT NOT NULL, cause TEXT NOT NULL, knobs TEXT NOT NULL,
  undo TEXT NOT NULL, change_id TEXT, started TEXT NOT NULL, ended TEXT
);
CREATE TABLE IF NOT EXISTS scheduled (
  id INTEGER PRIMARY KEY AUTOINCREMENT, incident_id TEXT NOT NULL, due TEXT NOT NULL, action TEXT NOT NULL, payload TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending'
);
CREATE TABLE IF NOT EXISTS artifact_truth (
  artifact_id TEXT PRIMARY KEY, incident_id TEXT NOT NULL, grp TEXT NOT NULL, role TEXT NOT NULL, cause TEXT
);
"""


class TruthStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.executescript(SCHEMA)

    def close(self) -> None:
        self._db.close()

    def _run(self, sql: str, args: tuple = ()) -> sqlite3.Cursor:
        with self._lock:
            cursor = self._db.execute(sql, args)
            self._db.commit()
            return cursor

    def _rows(self, sql: str, args: tuple = ()) -> list[tuple]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    # ------------------------------------------------------------------------------------------------------------------ incidents
    def add_incident(
        self,
        label: str,
        kind: str,
        causes: list[str],
        slices: list[str],
        magnitude: float,
        fingerprint: str,
        set_name: str,
        started: datetime,
    ) -> str:
        with self._lock:
            number = self._db.execute("SELECT COUNT(*) FROM incidents").fetchone()[0] + 1
            incident_id = f"TRUTH-{number:04d}"
            self._run(
                "INSERT INTO incidents VALUES (?,?,?,?,?,?,?,?,?,NULL)",
                (
                    incident_id,
                    label,
                    kind,
                    json.dumps(causes),
                    json.dumps(slices),
                    magnitude,
                    fingerprint,
                    set_name,
                    stamp(started),
                ),
            )
            return incident_id

    def end_incident(self, incident_id: str, ended: datetime) -> None:
        self._run("UPDATE incidents SET ended = ? WHERE id = ? AND ended IS NULL", (stamp(ended), incident_id))

    def incident(self, incident_id: str) -> dict[str, Any]:
        row = self._rows(
            "SELECT id, label, kind, causes, slices, magnitude, fingerprint, set_name, started, ended "
            "FROM incidents WHERE id = ?",
            (incident_id,),
        )
        if not row:
            raise KeyError(incident_id)
        keys = ("id", "label", "kind", "causes", "slices", "magnitude", "fingerprint", "set_name", "started", "ended")
        found = dict(zip(keys, row[0], strict=True))
        found["causes"], found["slices"] = json.loads(found["causes"]), json.loads(found["slices"])
        return found

    def markers(self) -> list[dict[str, Any]]:
        """Start and end of every injected incident: what the demo chart's vertical lines show."""
        rows = self._rows("SELECT id, label, started, ended FROM incidents ORDER BY started")
        return [{"id": i, "label": label, "start": s, "end": e} for i, label, s, e in rows]

    # ----------------------------------------------------------------------------------------------------------------- injections
    def add_injection(
        self, incident_id: str, knob: str, cause: str, knobs: dict, undo: dict, change_id: str | None, started: datetime
    ) -> int:
        cursor = self._run(
            "INSERT INTO injections (incident_id, knob, cause, knobs, undo, change_id, started) VALUES (?,?,?,?,?,?,?)",
            (incident_id, knob, cause, json.dumps(knobs), json.dumps(undo), change_id, stamp(started)),
        )
        return int(cursor.lastrowid)

    def end_injection(self, injection_id: int, ended: datetime) -> None:
        self._run("UPDATE injections SET ended = ? WHERE id = ? AND ended IS NULL", (stamp(ended), injection_id))

    def injection(self, injection_id: int) -> dict[str, Any]:
        rows = self._rows(
            "SELECT id, incident_id, knob, cause, knobs, undo, change_id, started, ended FROM injections WHERE id = ?",
            (injection_id,),
        )
        if not rows:
            raise KeyError(injection_id)
        return self._injection_dict(rows[0])

    def injections(self, incident_id: str | None = None, open_only: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT id, incident_id, knob, cause, knobs, undo, change_id, started, ended FROM injections WHERE 1 = 1"
        args: tuple = ()
        if incident_id:
            sql, args = sql + " AND incident_id = ?", (incident_id,)
        if open_only:
            sql += " AND ended IS NULL"
        return [self._injection_dict(r) for r in self._rows(sql + " ORDER BY id", args)]

    @staticmethod
    def _injection_dict(row: tuple) -> dict[str, Any]:
        keys = ("id", "incident_id", "knob", "cause", "knobs", "undo", "change_id", "started", "ended")
        found = dict(zip(keys, row, strict=True))
        found["knobs"], found["undo"] = json.loads(found["knobs"]), json.loads(found["undo"])
        return found

    # ------------------------------------------------------------------------------------------------------- scheduled actions
    def schedule(self, incident_id: str, due: datetime, action: str, payload: dict) -> int:
        return int(
            self._run(
                "INSERT INTO scheduled (incident_id, due, action, payload) VALUES (?,?,?,?)",
                (incident_id, stamp(due), action, json.dumps(payload)),
            ).lastrowid
        )

    def due(self, now: datetime) -> list[dict[str, Any]]:
        rows = self._rows(
            "SELECT id, incident_id, due, action, payload FROM scheduled WHERE status = 'pending' AND due <= ? ORDER BY due, id",
            (stamp(now),),
        )
        return [{"id": i, "incident_id": inc, "due": d, "action": a, "payload": json.loads(p)} for i, inc, d, a, p in rows]

    def pending(self, incident_id: str | None = None) -> list[dict[str, Any]]:
        sql = "SELECT id, incident_id, due, action, payload FROM scheduled WHERE status = 'pending'"
        rows = self._rows(
            sql + (" AND incident_id = ?" if incident_id else "") + " ORDER BY due, id", (incident_id,) if incident_id else ()
        )
        return [{"id": i, "incident_id": inc, "due": d, "action": a, "payload": json.loads(p)} for i, inc, d, a, p in rows]

    def finish(self, scheduled_id: int, status: str = "done") -> None:
        self._run("UPDATE scheduled SET status = ? WHERE id = ?", (status, scheduled_id))

    def cancel_pending(self) -> int:
        return self._run("UPDATE scheduled SET status = 'cancelled' WHERE status = 'pending'").rowcount

    # ------------------------------------------------------------------------------------------------------------------ artifacts
    def add_artifact_truth(self, artifact_id: str, incident_id: str, group: str, role: str, cause: str | None) -> None:
        self._run("INSERT INTO artifact_truth VALUES (?,?,?,?,?)", (artifact_id, incident_id, group, role, cause))

    def next_artifact_number(self) -> int:
        """Every artifact, published now or scheduled, has a row here, so this gives each a unique id."""
        return self._rows("SELECT COUNT(*) FROM artifact_truth")[0][0] + 1

    def artifact_truth(self, incident_id: str) -> list[dict[str, Any]]:
        rows = self._rows(
            "SELECT artifact_id, grp, role, cause FROM artifact_truth WHERE incident_id = ? ORDER BY artifact_id", (incident_id,)
        )
        return [{"artifact_id": a, "group": g, "role": r, "cause": c} for a, g, r, c in rows]
