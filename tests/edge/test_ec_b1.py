"""EC-B1: timeout and exception both get one retry; an unavailable item cannot halt the next check."""

import time

from rca.tools import call_tool
from rca.tools.base import Result, ToolArgs, ToolSpec
from tools_case import setup, window


def test_ec_b1(tmp_path):
    ctx = setup(tmp_path)
    calls = []

    def fails(context, arguments):
        calls.append(context.telemetry)
        raise RuntimeError("broken source")

    evidence = call_tool("broken", {}, ctx, {"broken": ToolSpec("broken", ToolArgs, fails, ())})
    assert evidence.status == "error" and evidence.unavailable_reason == "tool_error" and len(calls) == 2
    assert calls[0] is not calls[1]
    ctx.timeout_seconds = 0.01
    calls.clear()

    def slow(context, arguments):
        calls.append(context.telemetry)
        time.sleep(0.08)
        return Result()

    evidence = call_tool("slow", {}, ctx, {"slow": ToolSpec("slow", ToolArgs, slow, ())})
    assert evidence.status == "error" and len(calls) == 2 and calls[0] is not calls[1]
    ctx.timeout_seconds = 10
    assert call_tool("change_log", window(), ctx).status == "ok"  # next item still runs
    ctx.telemetry.close()
