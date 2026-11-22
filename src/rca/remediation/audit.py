"""Append-only remediation audit in the investigator database."""

import json
import sqlite3
from pathlib import Path

from rca.core.clock import Clock, RealClock

SCHEMA = """
CREATE TABLE IF NOT EXISTS audit_log (
 id INTEGER PRIMARY KEY, time TEXT NOT NULL, plan_id TEXT NOT NULL,
 plan_hash TEXT NOT NULL, actor TEXT NOT NULL, event TEXT NOT NULL,
 details TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log
 BEGIN SELECT RAISE(ABORT, 'audit log is append only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log
 BEGIN SELECT RAISE(ABORT, 'audit log is append only'); END;
"""


class AuditLog:
    def __init__(self, path: Path, clock: Clock | None = None):
        self.path = Path(path)
        self.clock = clock or RealClock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.executescript(SCHEMA)

    def append(self, plan_id: str, plan_hash: str, actor: str, event: str, details: dict) -> int:
        if not plan_id or len(plan_hash) != 64 or not actor or not event:
            raise ValueError("audit entry needs plan id, SHA-256, actor and event")
        with sqlite3.connect(self.path) as db:
            cursor = db.execute(
                "INSERT INTO audit_log(time,plan_id,plan_hash,actor,event,details) VALUES (?,?,?,?,?,?)",
                (self.clock.now().isoformat(), plan_id, plan_hash, actor, event, json.dumps(details, sort_keys=True)),
            )
            return cursor.lastrowid

    def entries(self, plan_id: str) -> list[dict]:
        with sqlite3.connect(f"file:{self.path.resolve()}?mode=ro", uri=True) as db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute("SELECT * FROM audit_log WHERE plan_id=? ORDER BY id", (plan_id,))]

    def latest(self, plan_id: str, *events: str) -> dict | None:
        """The newest entry of the given event kinds for a plan (any kind if none are named)."""
        rows = [row for row in self.entries(plan_id) if not events or row["event"] in events]
        return rows[-1] if rows else None
