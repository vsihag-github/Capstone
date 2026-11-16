"""EC-I4: irrelevant or absent text cannot be reported as no effect."""

from rca.tools import call_tool
from tools_case import setup, window
from tools_fixture import FAULT_START


def test_ec_i4(tmp_path):
    ctx = setup(tmp_path, [("noise", FAULT_START.isoformat(), "support_ticket", "support", "shipping colour puzzle")])
    result = call_tool("search_evidence_text", {**window(), "query": "payment gateway timeout"}, ctx)
    assert result.status == "no_data" and result.unavailable_reason == "no_data_in_window"
    assert "no text evidence found" in result.reason
    ctx.telemetry.close()
