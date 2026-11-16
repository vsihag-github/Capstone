"""latency_stats (plan step 5): response-time percentiles and the timeout rate against the same window of the previous 7 days.

The percentiles come from a histogram of 24 log-spaced bins and one for timeouts, so each is interpolated inside its bin and is
approximate; the checks use ratios, which this does not disturb (the evidence says so). A search that timed out has no time: it
counts in the timeout rate and in the top percentiles, at the timeout itself.
"""

from collections import defaultdict
from datetime import datetime, timedelta

import numpy as np

from rca.core.constants import LIMITS
from rca.telemetry import reader
from rca.telemetry.schema import TIMEOUT_BIN
from rca.tools.base import CategoryOrAll, Result, Status, ToolContext, WindowArgs, tool
from rca.tools.logs import error_lines
from rca.tools.stats import pooled_baseline, read_window, totals, two_proportion_p

SEARCH_SERVICE = "search"
QUANTILES = (0.5, 0.95, 0.99)


class LatencyArgs(WindowArgs):
    category: CategoryOrAll = "all"


def _histogram(ctx: ToolContext, start: datetime, end: datetime, category: str) -> dict[datetime, list[int]]:
    """The bins of each 5-minute bucket of the window (the minutes of `lat_hist` summed into buckets)."""
    where = "minute >= ? AND minute < ?" + ("" if category == "all" else " AND category = ?")
    params = [start.strftime(reader.MINUTE_FORMAT), end.strftime(reader.MINUTE_FORMAT)] + (
        [] if category == "all" else [category]
    )
    rows = ctx.telemetry.execute(f"SELECT minute, bin, SUM(n) FROM lat_hist WHERE {where} GROUP BY minute, bin", params)  # noqa: S608
    buckets: dict[datetime, list[int]] = defaultdict(lambda: [0] * (TIMEOUT_BIN + 1))
    for minute, bin_, n in rows:
        buckets[reader.floor_to(reader.parse_minute(minute), LIMITS.bucket_minutes)][bin_] += n
    return buckets


def _quantiles(ctx: ToolContext, bins: list[int]) -> list[float | None]:
    return reader.histogram_quantiles(bins, list(QUANTILES), ctx.spec.shop.latency.timeout_ms)


@tool("latency_stats", LatencyArgs, provides=("p95_ratio", "timeout_ratio"))
def latency_stats(ctx: ToolContext, args: LatencyArgs) -> Result:
    start, end = ctx.window(args.start, args.end)
    _, upto, cut = ctx.clip_to_final(start, end, False)  # responses are final when their bucket ends
    if upto <= start:
        return Result.without(
            Status.NO_DATA, "no bucket in the window is final yet: the data is still settling", (start, end), provisional=True
        )
    now = _histogram(ctx, start, upto, args.category)
    total_now = [sum(bins[i] for bins in now.values()) for i in range(TIMEOUT_BIN + 1)]
    searches = sum(total_now)
    if not searches:
        return Result.without(Status.NO_DATA, "there are no searches in the window", (start, upto), provisional=cut)
    floor = ctx.spec.thresholds.stages.min_monitor_count
    if searches < floor:
        return Result.without(Status.INSUFFICIENT_DATA, f"only {searches} searches in the window", (start, upto), provisional=cut)
    total_base = [0] * (TIMEOUT_BIN + 1)
    days = 0
    for day in range(1, LIMITS.history_days + 1):
        shift = timedelta(days=day)
        if ctx.excluded(start - shift, upto - shift):  # a day with a known incident in this window is not a baseline
            continue
        past = _histogram(ctx, start - shift, upto - shift, args.category)
        if past:
            days += 1
            for bins in past.values():
                total_base = [a + b for a, b in zip(total_base, bins, strict=True)]
    if not sum(total_base):
        return Result.without(
            Status.INSUFFICIENT_DATA, "there is no baseline from the previous days", (start, upto), provisional=cut
        )
    cells = np.array([args.category == "all" or cell[1] == args.category for cell in ctx.cells])
    seen = totals(read_window(ctx, start, upto), cells)
    base, _ = pooled_baseline(ctx, start, upto, cells)
    if not seen["ev_searches"] or not base["ev_searches"]:
        return Result.without(
            Status.INCONSISTENT, "latency histogram has searches but minute aggregates do not", (start, upto), provisional=cut
        )
    rate, rate_base = seen["ev_timeouts"] / seen["ev_searches"], base["ev_timeouts"] / base["ev_searches"]
    floor_rate = 0.5 / base["ev_searches"]  # avoid an infinite ratio when the baseline has no timeouts
    ratio = 1.0 if not seen["ev_timeouts"] and not base["ev_timeouts"] else rate / max(rate_base, floor_rate)
    q_now, q_base = _quantiles(ctx, total_now), _quantiles(ctx, total_base)
    numbers = {"n_searches": searches, "timeout_rate": rate, "timeout_rate_base": rate_base, "timeout_ratio": ratio}
    p_value = two_proportion_p(seen["ev_timeouts"], seen["ev_searches"], base["ev_timeouts"], base["ev_searches"], "up")
    if p_value is not None:
        numbers["timeout_p_value"] = p_value
    for label, value, reference in zip(("p50", "p95", "p99"), q_now, q_base, strict=True):
        numbers[f"{label}_ms"], numbers[f"{label}_base_ms"] = value, reference
        if reference:
            numbers[f"{label}_ratio"] = value / reference
    series = []
    for first in sorted(now):
        bins = now[first]
        series.append(
            {
                "start": first.isoformat(timespec="minutes"),
                "searches": sum(bins),
                "p95_ms": _quantiles(ctx, bins)[1],
                "timeout_rate": bins[TIMEOUT_BIN] / sum(bins),
            }
        )
    lines = error_lines(ctx, SEARCH_SERVICE, start, upto)
    where = "all categories" if args.category == "all" else args.category
    summary = (
        f"{where}: p95 {q_now[1]:.0f} ms against {q_base[1]:.0f} ms at baseline ({numbers['p95_ratio']:.2f} times), "
        f"timeouts {rate:.2%} against {rate_base:.2%}"
    )
    data = {
        "category": args.category,
        "approximate": "percentiles are approximate, interpolated inside histogram bins; compare ratios",
        "baseline_days": days,
        "series": series,
        "error_lines": lines,
    }
    return Result(Status.OK, "", summary, numbers, data, (start, upto), None, cut)
