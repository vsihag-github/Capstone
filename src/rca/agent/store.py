"""Durable investigation checkpoints and append-only event/evidence records."""

import json
import sqlite3
from pathlib import Path

from rca.agent.ranking import SignalFinding
from rca.core.clock import Clock, RealClock
from rca.obs import trace_event
from rca.tools import Evidence

SCHEMA = """
CREATE TABLE IF NOT EXISTS investigations (
 id TEXT PRIMARY KEY, incident_id TEXT NOT NULL, state TEXT NOT NULL,
 started_at TEXT NOT NULL, clock_mode TEXT NOT NULL, model_calls INTEGER NOT NULL DEFAULT 0,
 tool_calls INTEGER NOT NULL DEFAULT 0, work_seconds REAL NOT NULL DEFAULT 0,
 wait_seconds REAL NOT NULL DEFAULT 0, corpus_version TEXT, thresholds_hash TEXT,
 checkpoint TEXT NOT NULL DEFAULT '{}', outcome TEXT, report TEXT);
CREATE TABLE IF NOT EXISTS investigation_events (
 seq INTEGER PRIMARY KEY, time TEXT NOT NULL, scope TEXT NOT NULL,
 scope_id TEXT NOT NULL, type TEXT NOT NULL, payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS evidence (
 id TEXT PRIMARY KEY, investigation_id TEXT NOT NULL REFERENCES investigations(id),
 sequence INTEGER NOT NULL, record TEXT NOT NULL, label TEXT,
 UNIQUE(investigation_id, sequence));
CREATE INDEX IF NOT EXISTS investigations_incident ON investigations(incident_id);
CREATE INDEX IF NOT EXISTS investigation_events_scope ON investigation_events(scope, scope_id, seq);
CREATE TRIGGER IF NOT EXISTS investigation_events_no_update BEFORE UPDATE ON investigation_events
 BEGIN SELECT RAISE(ABORT, 'investigation events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS investigation_events_no_delete BEFORE DELETE ON investigation_events
 BEGIN SELECT RAISE(ABORT, 'investigation events are append-only'); END;
"""


class InvestigationStore:
    def __init__(self, path: Path, clock: Clock | None = None):
        self.path = Path(path)
        self.clock = clock or RealClock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            columns = {row[1] for row in db.execute("PRAGMA table_info(events)")}
            if "scope_id" in columns and "ts" not in columns:
                # Step 8 used the detector's table name. Preserve all existing rows and
                # free `events` for the incident store, including on an existing install.
                db.execute("ALTER TABLE events RENAME TO investigation_events")
            elif columns and "ts" not in columns:
                raise RuntimeError("unrecognized events schema; refusing to alter it")
            db.executescript(SCHEMA)

    def _open(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        return db

    def _event(self, db, scope: str, scope_id: str, kind: str, payload: dict):
        db.execute(
            "INSERT INTO investigation_events(time,scope,scope_id,type,payload) VALUES (?,?,?,?,?)",
            (self.clock.now().isoformat(), scope, scope_id, kind, json.dumps(payload, sort_keys=True)),
        )
        if scope == "investigation":
            trace_event(scope_id, kind, payload)  # tracing hook (rca.obs): a no-op unless Langfuse is configured

    def start(
        self,
        investigation_id: str,
        incident_id: str,
        *,
        clock_mode: str = "real",
        corpus_version: str | None = None,
        thresholds_hash: str | None = None,
    ) -> bool:
        """Only one active investigation per incident. Retries never overwrite a checkpoint."""
        with self._open() as db:
            db.execute("BEGIN IMMEDIATE")  # serialize concurrent queue handoffs
            existing = db.execute("SELECT incident_id FROM investigations WHERE id=?", (investigation_id,)).fetchone()
            if existing:
                if existing[0] != incident_id:
                    raise ValueError("investigation id belongs to a different incident")
                return False
            active = db.execute(
                "SELECT id FROM investigations WHERE incident_id=? "
                "AND state IN ('queued','running','awaiting_retest','awaiting_human_review')", (incident_id,)
            ).fetchone()
            if active:
                return False
            db.execute(
                "INSERT INTO investigations(id,incident_id,state,started_at,clock_mode,corpus_version,thresholds_hash) "
                "VALUES (?,?,?,?,?,?,?)",
                (
                    investigation_id,
                    incident_id,
                    "queued",
                    self.clock.now().isoformat(),
                    clock_mode,
                    corpus_version,
                    thresholds_hash,
                ),
            )
            self._event(db, "investigation", investigation_id, "investigation_queued", {"incident_id": incident_id})
        return True

    def close_reset(self, at: str) -> list[str]:
        """Retire all investigations started by reset time, including already-closed incidents."""
        with self._open() as db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute(
                "SELECT id FROM investigations WHERE substr(started_at,1,19) <= ? AND state != 'closed_reset'", (at,)
            ).fetchall()
            for row in rows:
                db.execute("UPDATE investigations SET state='closed_reset' WHERE id=?", (row[0],))
                self._event(db, "investigation", row[0], "closed_on_reset", {"reason": "shop reset"})
            return [row[0] for row in rows]

    def claim(self, investigation_id: str) -> bool:
        """Only one worker can begin (or resume) this investigation."""
        with self._open() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT state FROM investigations WHERE id=?", (investigation_id,)).fetchone()
            if row is None or row[0] not in ("queued", "interrupted", "awaiting_retest"):
                return False
            previous = row[0]
            db.execute("UPDATE investigations SET state='running' WHERE id=?", (investigation_id,))
            if previous != "awaiting_retest":
                self._event(db, "investigation", investigation_id, "investigation_started", {})
            return True

    def next_model_retry(self) -> dict | None:
        with self._open() as db:
            row = db.execute(
                "SELECT * FROM investigations WHERE state='awaiting_model_configuration' ORDER BY started_at,id LIMIT 1"
            ).fetchone()
            return dict(row) if row else None

    def claim_model_retry(self, investigation_id: str) -> bool:
        with self._open() as db:
            cursor = db.execute(
                "UPDATE investigations SET state='running' WHERE id=? AND state='awaiting_model_configuration'",
                (investigation_id,),
            )
            if cursor.rowcount != 1:
                return False
            self._event(db, "investigation", investigation_id, "model_retry_started", {})
        return True

    def next_pending(self, exclude: tuple[str, ...] = ()) -> dict | None:
        with self._open() as db:
            excluded = "" if not exclude else f"AND id NOT IN ({','.join('?' for _ in exclude)})"
            row = db.execute(
                "SELECT * FROM investigations WHERE state IN ('queued','interrupted','awaiting_retest') "
                f"{excluded} ORDER BY CASE WHEN state='awaiting_retest' THEN 1 ELSE 0 END, started_at,id LIMIT 1",  # noqa: S608
                exclude,
            ).fetchone()
            return dict(row) if row else None

    def finish_report(self, investigation_id: str, report: dict) -> None:
        """Atomically publish a cited inconclusive report; do not turn a ranking into a confirmed cause."""
        if report.get("outcome") != "inconclusive" or report.get("retest", {}).get("status") != "confirmed":
            raise ValueError("this report path requires a confirmed drop and an inconclusive cause")
        with self._open() as db:
            db.execute("BEGIN IMMEDIATE")
            cursor = db.execute(
                "UPDATE investigations SET state='report_ready',outcome=?,report=? WHERE id=? AND state='running'",
                (report["outcome"], json.dumps(report, sort_keys=True), investigation_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("report requires a running investigation")
            self._event(db, "investigation", investigation_id, "report_ready", {
                "outcome": report["outcome"], "reason": report["reason"],
            })

    def finish_incomplete(self, investigation_id: str, reason: str) -> None:
        with self._open() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT state FROM investigations WHERE id=?", (investigation_id,)).fetchone()
            if row is None or row[0] != "running":
                raise ValueError("investigation must be running")
            db.execute("UPDATE investigations SET state='incomplete' WHERE id=?", (investigation_id,))
            self._event(db, "investigation", investigation_id, "incomplete", {"reason": reason})

    def record_model_calls(self, investigation_id: str, attempts: int) -> None:
        """Count every attempted model call, including retries; do not count unconfigured calls."""
        if attempts < 0:
            raise ValueError("attempt count cannot be negative")
        with self._open() as db:
            cursor = db.execute(
                "UPDATE investigations SET model_calls=model_calls+? WHERE id=? AND state='running'",
                (attempts, investigation_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("model calls require a running investigation")

    def request_human_review(self, investigation_id: str, reason: str, *, incomplete: bool = False) -> bool:
        """Persist an auditable handoff; never manufacture a ranking or a reviewer decision."""
        if not reason.strip():
            raise ValueError("human review needs a reason")
        with self._open() as db:
            db.execute("BEGIN IMMEDIATE")
            cursor = db.execute(
                "UPDATE investigations SET state='awaiting_human_review' WHERE id=? AND state='running'",
                (investigation_id,),
            )
            if cursor.rowcount != 1:
                return False
            self._event(
                db, "investigation", investigation_id, "review_requested", {"reason": reason, "incomplete": incomplete}
            )
        return True

    def respond_to_review(
        self, investigation_id: str, reviewer: str, note: str, decision: str, expected_event_seq: int
    ) -> bool:
        """Record a human response, never convert an unvalidated model attempt into a diagnosis."""
        if decision not in ("note", "inconclusive"):
            raise ValueError("decision must be note or inconclusive")
        if not 2 <= len(reviewer.strip()) <= 80 or not 3 <= len(note.strip()) <= 1000:
            raise ValueError("reviewer (2–80) and note (3–1000) are required")
        with self._open() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT state FROM investigations WHERE id=?", (investigation_id,)).fetchone()
            if row is None or row["state"] != "awaiting_human_review":
                return False
            latest = db.execute(
                "SELECT COALESCE(MAX(seq), 0) FROM investigation_events WHERE scope='investigation' AND scope_id=?",
                (investigation_id,),
            ).fetchone()[0]
            if latest != expected_event_seq:
                return False
            self._event(db, "investigation", investigation_id, "review_responded", {
                "reviewer": reviewer.strip(), "note": note.strip(), "decision": decision,
            })
            if decision == "note" and self._can_retry_pre_network(db, investigation_id):
                self._schedule_model_retry(db, investigation_id)
            if decision == "inconclusive":
                db.execute("UPDATE investigations SET state='incomplete' WHERE id=?", (investigation_id,))
        return True

    @staticmethod
    def _can_retry_pre_network(db, investigation_id: str) -> bool:
        row = db.execute("SELECT model_calls FROM investigations WHERE id=?", (investigation_id,)).fetchone()
        events = db.execute(
            "SELECT type,payload FROM investigation_events WHERE scope='investigation' AND scope_id=? ORDER BY seq",
            (investigation_id,),
        ).fetchall()
        failures = [json.loads(event["payload"]).get("error") for event in events
                    if event["type"] == "model_call_finished"]
        return bool(row and row["model_calls"] == 0
                    and any(event["type"] == "ranking_ready" for event in events)
                    and not any(event["type"] in ("model_retry_requested", "ranking_proposed") for event in events)
                    and failures == ["language model not configured"])

    def _schedule_model_retry(self, db, investigation_id: str) -> None:
        db.execute("UPDATE investigations SET state='awaiting_model_configuration' WHERE id=?", (investigation_id,))
        self._event(db, "investigation", investigation_id, "model_retry_requested", {
            "reason": "reviewer responded; retry only after local model configuration",
        })

    def request_model_retry(self, investigation_id: str, expected_event_seq: int) -> bool:
        """Schedule one config-gated retry of a pre-network failure, using saved evidence, never reviewer text."""
        with self._open() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT state,model_calls FROM investigations WHERE id=?", (investigation_id,)
            ).fetchone()
            if row is None or row["state"] != "awaiting_human_review" or row["model_calls"] != 0:
                return False
            events = db.execute(
                "SELECT seq,type,payload FROM investigation_events WHERE scope='investigation' AND scope_id=? ORDER BY seq",
                (investigation_id,),
            ).fetchall()
            if not events or events[-1]["seq"] != expected_event_seq:
                return False
            if not any(event["type"] == "review_responded" for event in events):
                return False
            if not self._can_retry_pre_network(db, investigation_id):
                return False
            self._schedule_model_retry(db, investigation_id)
        return True

    def reviews_pending(self) -> list[dict]:
        """Pending human decisions, oldest first."""
        with self._open() as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT id,incident_id,started_at,model_calls,tool_calls FROM investigations "
                    "WHERE state='awaiting_human_review' ORDER BY started_at,id"
                )
            ]

    def await_retest(self, investigation_id: str) -> None:
        """Release the worker while the post-trigger bucket settles; keep evidence and checkpoint."""
        with self._open() as db:
            cursor = db.execute(
                "UPDATE investigations SET state='awaiting_retest' WHERE id=? AND state='running'", (investigation_id,)
            )
            if cursor.rowcount != 1:
                raise ValueError("investigation must be running to await the re-test")
            self._event(db, "investigation", investigation_id, "waiting_for_retest", {})

    def evidence_for(self, investigation_id: str) -> list[dict]:
        with self._open() as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT id,sequence,record FROM evidence WHERE investigation_id=? ORDER BY sequence", (investigation_id,)
                )
            ]

    def event(self, investigation_id: str, kind: str, payload: dict):
        with self._open() as db:
            self._event(db, "investigation", investigation_id, kind, payload)

    def checkpoint(self, investigation_id: str, step: str, evidence_ids: list[str], *, tool_calls: int = 0):
        with self._open() as db:
            row = db.execute("SELECT checkpoint FROM investigations WHERE id=?", (investigation_id,)).fetchone()
            if row is None:
                raise ValueError("unknown investigation")
            state = json.loads(row[0])
            if step in state.get("steps", []):
                return
            state.setdefault("steps", []).append(step)
            state.setdefault("evidence_ids", []).extend(evidence_ids)
            db.execute(
                "UPDATE investigations SET checkpoint=?,state='running',tool_calls=? WHERE id=?",
                (json.dumps(state, sort_keys=True), tool_calls, investigation_id),
            )
            self._event(db, "investigation", investigation_id, "step_finished", {"step": step})

    def save_findings(self, investigation_id: str, findings: dict[str, SignalFinding]) -> None:
        """Checkpoint the full signal table and its trace events in one transaction, once."""
        with self._open() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT checkpoint,state FROM investigations WHERE id=?", (investigation_id,)
            ).fetchone()
            if row is None or row["state"] != "running":
                raise ValueError("investigation must be running to label evidence")
            state = json.loads(row["checkpoint"])
            if "labels" in state.get("steps", []):
                return
            for signal_id, finding in findings.items():
                if signal_id != finding.signal:
                    raise ValueError("finding does not match its signal ID")
                self._event(db, "investigation", investigation_id, "evidence_labelled", finding.model_dump())
            state.setdefault("steps", []).append("labels")
            db.execute(
                "UPDATE investigations SET checkpoint=? WHERE id=?",
                (json.dumps(state, sort_keys=True), investigation_id),
            )
            self._event(db, "investigation", investigation_id, "step_finished", {"step": "labels"})

    def add_evidence(self, investigation_id: str, record: Evidence, label: str | None = None) -> str:
        with self._open() as db:
            row = db.execute(
                "SELECT COALESCE(max(sequence),0)+1 FROM evidence WHERE investigation_id=?", (investigation_id,)
            ).fetchone()
            number = row[0]
            evidence_id = f"{investigation_id}:E{number}"
            db.execute(
                "INSERT INTO evidence VALUES (?,?,?,?,?)",
                (evidence_id, investigation_id, number, record.model_dump_json(), label),
            )
            db.execute("UPDATE investigations SET tool_calls=tool_calls+1 WHERE id=?", (investigation_id,))
            self._event(
                db,
                "investigation",
                investigation_id,
                "tool_result",
                {"evidence_id": evidence_id, "tool": record.tool, "status": record.status.value},
            )
        return evidence_id

    def interrupt_running(self) -> list[str]:
        """Crash recovery preserves checkpoints; caller resumes from the first missing step."""
        with self._open() as db:
            rows = db.execute("SELECT id FROM investigations WHERE state='running' ORDER BY started_at,id").fetchall()
            for row in rows:
                db.execute("UPDATE investigations SET state='interrupted' WHERE id=?", (row[0],))
                self._event(db, "investigation", row[0], "investigation_interrupted", {})
        return [row[0] for row in rows]

    def get(self, investigation_id: str) -> dict | None:
        with self._open() as db:
            row = db.execute("SELECT * FROM investigations WHERE id=?", (investigation_id,)).fetchone()
            return dict(row) if row else None

    def list_investigations(self) -> list[dict]:
        with self._open() as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT id,incident_id,state,started_at,outcome,tool_calls FROM investigations "
                    "ORDER BY started_at DESC,id DESC"
                )
            ]

    def events_after(self, seq: int, investigation_id: str) -> list[dict]:
        with self._open() as db:
            rows = db.execute(
                "SELECT * FROM investigation_events WHERE seq>? AND scope='investigation' AND scope_id=? ORDER BY seq",
                (seq, investigation_id),
            ).fetchall()
            return [dict(row) for row in rows]
