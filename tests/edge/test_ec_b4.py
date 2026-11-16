"""EC-B4: an available empty change log differs from an unavailable source."""

import sqlite3

from rca.tools import call_tool
from tools_case import setup, window


def test_ec_b4(tmp_path):
    ctx = setup(tmp_path)
    empty = call_tool("change_log", window(), ctx)
    assert empty.status == "ok" and empty.data["source_status"] == "available"
    assert empty.numbers["n_changes"] == 0 and "No changes" in empty.summary
    ctx.telemetry.close()
    with sqlite3.connect(tmp_path / "telemetry.db") as writer:
        writer.execute("DROP TABLE change_log")
    ctx = setup_existing(tmp_path)
    missing = call_tool("change_log", window(), ctx)
    assert missing.status == "error" and missing.data["source_status"] == "unavailable"
    assert missing.unavailable_reason == "tool_error"
    ctx.telemetry.close()


def setup_existing(folder):
    from rca.core.spec import load_spec
    from rca.tools.base import ToolContext
    from tools_fixture import AS_OF

    return ToolContext.open(folder, load_spec(), AS_OF)
