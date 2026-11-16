"""EC-B2: missing rows are unavailable, not proof of no effect."""

from rca.tools import call_tool
from tools_case import setup, window


def test_ec_b2(tmp_path):
    ctx = setup(tmp_path)
    evidence = call_tool("kpi_timeseries", window(), ctx)
    assert evidence.status == "no_data"
    assert evidence.unavailable_reason == "no_data_in_window"
    assert not evidence.numbers
    ctx.telemetry.close()
