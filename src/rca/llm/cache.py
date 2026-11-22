"""SQLite response cache, and record-and-replay of an investigation (the demo's safety net).

`ResponseCache` maps the SHA-256 of the canonical chat request to the reply (text, finish reason, usage):

    key = sha256(json(model, messages, temperature, max_tokens, seed, response_format, chat_template_kwargs))

The prompt text is in the key, so a changed prompt cannot hit a stale entry; `seed` is in it, so a retry (a new seed) is a
different entry; `stream` is not (the text is the same). Modes:

    readwrite  a hit is returned, a miss goes to the endpoint and is stored      (reruns, resumed runs, report regeneration)
    replay     a hit is returned, a miss raises `ReplayMiss`; the endpoint is never called  (the demo with no endpoint)
    off        nothing is read or written

A hit is flagged: the gateway logs it with `cache_hit = 1` and zero queue time, so no latency number is ever taken from it (filter
`llm_calls` on `cache_hit = 0`). Entries written while `held_out` is set (the held-out evaluation run), or marked later with
`mark_held_out`, are never deleted, never overwritten and never un-marked: SQLite triggers refuse it, not only this class.

`ToolTape` does the same for tool results: in record mode a call runs the real tool and stores its `Evidence`; in replay mode the
stored `Evidence` is returned and the shop's telemetry is not needed. A tape plus a cache replays a whole investigation with no
endpoint and no database, at zero calls. Time comes from `core.clock`, never the system clock.
"""

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from rca.core.clock import Clock, RealClock
from rca.llm.client import Reply
from rca.tools.base import Evidence, ToolContext, call_tool

Mode = Literal["readwrite", "replay", "off"]
# What makes two requests the same request. `stream` is left out on purpose; so is anything the server ignores.
KEY_FIELDS = ("model", "messages", "temperature", "max_tokens", "seed", "response_format", "chat_template_kwargs")


class ReplayMiss(Exception):
    """Replay mode found no recorded reply (or tool result) for this request. Nothing was sent. Text has no prompt content."""


def canonical(payload: dict[str, Any]) -> str:
    return json.dumps(
        {k: payload[k] for k in KEY_FIELDS if k in payload}, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )


def request_key(payload: dict[str, Any]) -> str:
    return hashlib.sha256(canonical(payload).encode()).hexdigest()


SCHEMA = """
CREATE TABLE IF NOT EXISTS responses (
 key TEXT PRIMARY KEY, investigation_id TEXT NOT NULL, purpose TEXT NOT NULL,
 text TEXT NOT NULL, finish_reason TEXT NOT NULL, prompt_tokens INTEGER, completion_tokens INTEGER,
 created TEXT NOT NULL, hits INTEGER NOT NULL DEFAULT 0, held_out INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS responses_investigation ON responses(investigation_id);
CREATE TRIGGER IF NOT EXISTS responses_held_out_no_delete BEFORE DELETE ON responses WHEN OLD.held_out = 1
 BEGIN SELECT RAISE(ABORT, 'held-out cache entries are never deleted'); END;
CREATE TRIGGER IF NOT EXISTS responses_held_out_no_change BEFORE UPDATE ON responses
 WHEN OLD.held_out = 1 AND (NEW.held_out != 1 OR NEW.text != OLD.text OR NEW.key != OLD.key
  OR NEW.finish_reason != OLD.finish_reason)
 BEGIN SELECT RAISE(ABORT, 'held-out cache entries are never changed'); END;
CREATE TABLE IF NOT EXISTS tape (
 investigation_id TEXT NOT NULL, key TEXT NOT NULL, nth INTEGER NOT NULL, tool TEXT NOT NULL, record TEXT NOT NULL,
 created TEXT NOT NULL, held_out INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (investigation_id, key, nth));
CREATE TRIGGER IF NOT EXISTS tape_held_out_no_delete BEFORE DELETE ON tape WHEN OLD.held_out = 1
 BEGIN SELECT RAISE(ABORT, 'held-out tape entries are never deleted'); END;
CREATE TRIGGER IF NOT EXISTS tape_held_out_no_change BEFORE UPDATE ON tape
 WHEN OLD.held_out = 1 AND (NEW.held_out != 1 OR NEW.record != OLD.record)
 BEGIN SELECT RAISE(ABORT, 'held-out tape entries are never changed'); END;
"""


@dataclass
class CacheStats:
    hits: int = 0
    misses: int = 0
    stored: int = 0


class _Database:
    def __init__(self, path: Path, clock: Clock | None):
        self.path = Path(path)
        self.clock = clock or RealClock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.executescript(SCHEMA)

    def _open(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def mark_held_out(self, investigation_prefix: str) -> int:
        """Mark every entry (reply, tool result) of the investigations whose id starts with the prefix. One way: never undone."""
        like = investigation_prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        with self._open() as db:
            moved = db.execute(
                "UPDATE responses SET held_out = 1 WHERE investigation_id LIKE ? ESCAPE '\\' AND held_out = 0", (like,)
            ).rowcount
            moved += db.execute(
                "UPDATE tape SET held_out = 1 WHERE investigation_id LIKE ? ESCAPE '\\' AND held_out = 0", (like,)
            ).rowcount
        return moved

    def clear(self) -> int:
        """Delete everything that is not held out; returns how many rows went. Held-out rows stay."""
        with self._open() as db:
            return (
                db.execute("DELETE FROM responses WHERE held_out = 0").rowcount
                + db.execute("DELETE FROM tape WHERE held_out = 0").rowcount
            )


class ResponseCache(_Database):
    def __init__(self, path: Path, *, mode: Mode = "readwrite", held_out: bool = False, clock: Clock | None = None):
        super().__init__(path, clock)
        self.mode, self.held_out = mode, held_out
        self.stats = CacheStats()

    def key(self, payload: dict[str, Any]) -> str:
        return request_key(payload)

    def get(self, payload: dict[str, Any], key: str | None = None) -> Reply | None:
        """The stored reply, or None on a miss (readwrite); on a miss in replay mode, `ReplayMiss`."""
        if self.mode == "off":
            return None
        key = key or self.key(payload)
        with self._open() as db:
            row = db.execute(
                "SELECT text, finish_reason, prompt_tokens, completion_tokens FROM responses WHERE key = ?", (key,)
            ).fetchone()
            if row:
                db.execute("UPDATE responses SET hits = hits + 1 WHERE key = ?", (key,))
        if row:
            self.stats.hits += 1
            return Reply(*row)
        self.stats.misses += 1
        if self.mode == "replay":
            raise ReplayMiss("replay has no recorded reply for this request (the prompt or its settings changed)")
        return None

    def put(self, payload: dict[str, Any], reply: Reply, investigation_id: str, purpose: str, key: str | None = None) -> None:
        if self.mode != "readwrite":
            return
        with self._open() as db:
            cursor = db.execute(
                "INSERT INTO responses(key, investigation_id, purpose, text, finish_reason, prompt_tokens, completion_tokens,"
                " created,"
                " held_out) VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(key) DO NOTHING",
                (
                    key or self.key(payload),
                    investigation_id,
                    purpose,
                    reply.text,
                    reply.finish_reason,
                    reply.prompt_tokens,
                    reply.completion_tokens,
                    self.clock.now().isoformat(),
                    int(self.held_out),
                ),
            )
            self.stats.stored += cursor.rowcount

    def count(self, held_out: bool | None = None) -> int:
        with self._open() as db:
            where = "" if held_out is None else f" WHERE held_out = {int(held_out)}"
            return db.execute(f"SELECT count(*) FROM responses{where}").fetchone()[0]


def tool_key(name: str, args: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps({"tool": name, "args": args}, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class ToolTape(_Database):
    """Record or replay the `Evidence` of an investigation's tool calls (same arguments in the same order: same result)."""

    def __init__(
        self, path: Path, *, mode: Literal["record", "replay"] = "record", held_out: bool = False, clock: Clock | None = None
    ):
        super().__init__(path, clock)
        self.mode, self.held_out = mode, held_out
        self._seen: dict[tuple[str, str], int] = {}

    def call(self, investigation_id: str, name: str, args: dict[str, Any], ctx: ToolContext | None = None) -> Evidence:
        key = tool_key(name, args)
        nth = self._seen.get((investigation_id, key), 0)
        self._seen[(investigation_id, key)] = nth + 1
        if self.mode == "replay":
            with self._open() as db:
                row = db.execute(
                    "SELECT record FROM tape WHERE investigation_id = ? AND key = ? AND nth = ?", (investigation_id, key, nth)
                ).fetchone()
            if row is None:
                raise ReplayMiss(f"replay has no recorded result for tool call {name} #{nth + 1}")
            return Evidence.model_validate_json(row[0])
        if ctx is None:
            raise ValueError("recording a tool call needs the tool context")
        evidence = call_tool(name, args, ctx)
        with self._open() as db:
            db.execute(
                "INSERT INTO tape(investigation_id, key, nth, tool, record, created, held_out) VALUES (?,?,?,?,?,?,?) "
                "ON CONFLICT DO NOTHING",
                (investigation_id, key, nth, name, evidence.model_dump_json(), self.clock.now().isoformat(), int(self.held_out)),
            )
        return evidence

    def rewind(self) -> None:
        """Start the investigation again from its first call (a replay of the same tape)."""
        self._seen.clear()
