"""EC-B7: windows past the alert are rejected, including those that otherwise hold valid rows."""

from datetime import timedelta

from rca.tools import call_tool
from tools_case import setup, window
from tools_fixture import AS_OF


def test_ec_b7(tmp_path):
    ctx = setup(tmp_path)
    future = {**window(), "end": (AS_OF + timedelta(minutes=5)).isoformat()}
    for name in ("kpi_timeseries", "funnel_compare", "search_evidence_text", "change_log"):
        args = {**future, **({"query": "search errors"} if name == "search_evidence_text" else {})}
        record = call_tool(name, args, ctx)
        assert record.status == "error" and "after the as-of time" in record.reason
    ctx.telemetry.close()
