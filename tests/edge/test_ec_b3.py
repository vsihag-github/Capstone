"""EC-B3: impossible funnel counts make the affected evidence unavailable, not a zero-effect claim."""

import sqlite3

from rca.tools import call_tool
from tools_case import setup, window
from tools_fixture import FAULT_START


def test_ec_b3(tmp_path):
    ctx = setup(tmp_path)
    minute = FAULT_START.strftime("%Y-%m-%dT%H:%M")
    with sqlite3.connect(tmp_path / "telemetry.db") as writer:
        writer.execute(
            "INSERT INTO minute_agg (minute,qtype,category,device,sess_started,sess_click,sess_atc) VALUES (?,?,?,?,?,?,?)",
            (minute, "head", "apparel", "web", 100, 150, 20),
        )
    evidence = call_tool("kpi_timeseries", {**window(), "slice": "category:apparel"}, ctx)
    assert evidence.status == "inconsistent" and evidence.unavailable_reason == "data_inconsistency"
    assert "sess_click" in evidence.reason
    ctx.telemetry.close()
