"""Sampled log lines for the tools (plan step 5): up to 5 error lines, cleaned, cut, and marked as untrusted text.

A log line is data from the shop and may say anything, so it is never treated as an instruction: control characters go, it is cut
to a fixed length, and it travels in a structure that says `untrusted`. The lines are spread evenly over the window so a burst at
one end does not hide the rest.
"""

import sqlite3
from datetime import datetime, timedelta

from rca.core.constants import TOOL_LIMITS
from rca.tools.base import ToolContext, clean_text
from rca.tools.changes import parse_ts

LOOKED_AT = 5000  # the most lines read before one is picked


def error_lines(ctx: ToolContext, service: str, start: datetime, end: datetime) -> list[dict]:
    """Up to `TOOL_LIMITS.error_lines` error lines of `service` between start and end, oldest first. None if there are none (or
    the sample cannot be read)."""
    try:
        rows = ctx.telemetry.execute(
            "SELECT ts, message FROM logs_sample WHERE level = 'ERROR' AND service = ? "
            "AND ts >= ? AND ts < ? ORDER BY ts LIMIT ?",
            (service, start.isoformat(), (end + timedelta(seconds=1)).isoformat(), LOOKED_AT),
        ).fetchall()
    except sqlite3.Error:
        return []
    inside = [(parse_ts(ts), message) for ts, message in rows]
    inside = [(moment, message) for moment, message in inside if start <= moment <= min(end, ctx.as_of)]
    wanted = min(TOOL_LIMITS.error_lines, len(inside))
    chosen = [inside[i * len(inside) // wanted] for i in range(wanted)]
    return [
        {"time": moment.isoformat(timespec="seconds"), "text": clean_text(message, TOOL_LIMITS.log_line_chars), "untrusted": True}
        for moment, message in chosen
    ]
