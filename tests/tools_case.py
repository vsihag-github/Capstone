"""Small shared setup for step-5 edge-case proof. No truth or future telemetry is consulted."""

import sqlite3
from datetime import timedelta

from rca.core.clock import FakeClock
from rca.core.spec import load_spec
from rca.telemetry.changelog import TelemetryDb
from rca.tools import call_tool
from rca.tools.base import IncidentContext, ToolContext
from tools_fixture import AS_OF, TODAY, utc


def setup(tmp_path, rows=()):
    db = TelemetryDb(tmp_path / "telemetry.db", FakeClock(utc(AS_OF)))
    db.close()
    if rows:
        with sqlite3.connect(tmp_path / "telemetry.db") as writer:
            writer.executemany("INSERT INTO text_artifacts VALUES (?, ?, ?, ?, ?)", rows)
    return ToolContext.open(tmp_path, load_spec(), AS_OF, IncidentContext(onset=TODAY + timedelta(hours=12)))


def window(start=12, end=13):
    return {"start": (TODAY + timedelta(hours=start)).isoformat(), "end": (TODAY + timedelta(hours=end)).isoformat()}


def ask(ctx, tool, **args):
    return call_tool(tool, args, ctx)
