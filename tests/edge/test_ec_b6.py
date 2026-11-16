"""EC-B6: unknown slices, versions and invalid windows return structured refusals."""

from datetime import timedelta

from rca.tools import call_tool
from tools_case import setup, window
from tools_fixture import AS_OF, TODAY, utc


def test_ec_b6(tmp_path):
    ctx = setup(tmp_path)
    bad_slice = call_tool("kpi_timeseries", {**window(), "slice": "not-a-monitor"}, ctx)
    bad_window = call_tool("kpi_timeseries", {"start": AS_OF.isoformat(), "end": TODAY.isoformat()}, ctx)
    for record in (bad_slice, bad_window):
        assert record.status == "error" and record.unavailable_reason == "tool_error" and record.reason
    ctx.telemetry.close()
    from rca.core.clock import FakeClock
    from rca.telemetry.changelog import TelemetryDb

    telemetry = TelemetryDb(tmp_path / "telemetry.db", FakeClock(utc(AS_OF)))
    telemetry.publish_config_version(
        "v1", "ranker", {"title_match_weight": 1.0}, "operator", "before", ts=utc(AS_OF - timedelta(hours=2))
    )
    telemetry.close()
    ctx = setup(tmp_path)
    bad_version = call_tool("config_diff", {"to_version": "v999"}, ctx)
    assert bad_version.status == "error" and "v999" in bad_version.reason
    ctx.telemetry.close()
