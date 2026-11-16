"""mix_vs_rate (plan step 5): how much of the KPI change is a shift in who is shopping, and how much is how each group converts.

For segments i with baseline traffic shares w0 and KPIs r0, and current shares w1 and KPIs r1 (K = sum of w x r):

    total change = K1 - K0
    mix effect   = sum of (w1 - w0) x r0      what would have happened had traffic moved and each segment kept its baseline rate
    rate effect  = sum of w1 x (r1 - r0)      what comes from the segments converting differently

and the two add up to the total exactly. The baseline shares and rates are the detector's: pooled over the same hour of the
previous 7 days, hour by hour for a window that crosses an hour, and weighted by the sessions the window holds in each hour.
"""

from typing import Literal

import numpy as np

from rca.core.constants import CATEGORIES, DEVICES, QUERY_TYPES
from rca.detector.monitors import COLUMN_OF
from rca.tools.base import Result, Status, ToolContext, WindowArgs, pct, tool
from rca.tools.stats import inconsistency, make_baselines, rate_monitor, read_window, totals


class MixArgs(WindowArgs):
    dimension: Literal["query", "category", "device", "cells"] = "cells"


def _segments(dimension: str, cells: list[tuple[str, str, str]]) -> dict[str, tuple[tuple[str, str], ...]]:
    """The segments and the cell columns that pick each one."""
    if dimension == "cells":
        return {"/".join(cell): (("qtype", cell[0]), ("category", cell[1]), ("device", cell[2])) for cell in cells}
    values = {"query": QUERY_TYPES, "category": CATEGORIES, "device": DEVICES}[dimension]
    return {value: ((COLUMN_OF[dimension], value),) for value in values}


@tool("mix_vs_rate", MixArgs, provides=("mix_share_pct", "rate_share_pct"))
def mix_vs_rate(ctx: ToolContext, args: MixArgs) -> Result:
    start, end = ctx.window(args.start, args.end)
    _, upto, cut = ctx.clip_to_final(start, end, True)
    if upto <= start:
        return Result.without(
            Status.NO_DATA, "no bucket in the window is final yet: the data is still settling", (start, end), provisional=True
        )
    table = read_window(ctx, start, upto)
    if not table.present.any():
        return Result.without(Status.NO_DATA, "there is no telemetry in the window", (start, upto), provisional=cut)
    problem = inconsistency(totals(table, np.ones(len(ctx.cells), dtype=bool)), ctx.spec.thresholds.stages.min_monitor_count)
    if problem:
        return Result.without(Status.INCONSISTENT, problem, (start, upto), provisional=cut)
    segments = _segments(args.dimension, ctx.cells)
    monitors = {name: rate_monitor(where, "kpi", name) for name, where in segments.items()}
    baselines = make_baselines(ctx, list(monitors.values()))
    missing = table.missing(ctx.spec.thresholds.gap_rules.min_minutes_present)
    series = {name: table.series(monitor, baselines.masks[monitor.name]) for name, monitor in monitors.items()}
    hours: dict = {}  # hour -> segment -> [sessions, carts]
    for i in range(table.size):
        if missing[i]:
            continue
        slot = hours.setdefault(table.bucket_start(i).replace(minute=0), {})
        for name, (n, x) in series.items():
            counts = slot.setdefault(name, [0, 0])
            counts[0] += int(n[i])
            counts[1] += int(x[i])
    floor = ctx.spec.thresholds.stages.min_monitor_count
    now_n, now_x = dict.fromkeys(segments, 0), dict.fromkeys(segments, 0)
    expected_n, expected_x = dict.fromkeys(segments, 0.0), dict.fromkeys(segments, 0.0)
    unbased: set[str] = set()
    for hour, per_segment in hours.items():
        rates = baselines.rates_at(hour)
        usable = {name: rates[monitors[name].name] for name in segments if rates[monitors[name].name] is not None}
        unbased |= set(segments) - set(usable)
        base_total = sum(rate.n_base for rate in usable.values())
        window_total = sum(counts[0] for counts in per_segment.values())
        for name, counts in per_segment.items():
            now_n[name] += counts[0]
            now_x[name] += counts[1]
            if name in usable and base_total:
                weight = window_total * usable[name].n_base / base_total  # sessions at the baseline mix
                expected_n[name] += weight
                expected_x[name] += weight * usable[name].p0
    kept = [name for name in segments if now_n[name] >= floor and expected_n[name] > 0 and name not in unbased]
    skipped = len(segments) - len(kept)
    if not kept:
        return Result.without(
            Status.INSUFFICIENT_DATA, f"no {args.dimension} has {floor} sessions and a baseline", (start, upto), provisional=cut
        )
    sum_now, sum_expected = sum(now_n[name] for name in kept), sum(expected_n[name] for name in kept)
    w1 = {name: now_n[name] / sum_now for name in kept}
    w0 = {name: expected_n[name] / sum_expected for name in kept}
    r1 = {name: now_x[name] / now_n[name] for name in kept}
    r0 = {name: expected_x[name] / expected_n[name] for name in kept}
    k0, k1 = sum(w0[n] * r0[n] for n in kept), sum(w1[n] * r1[n] for n in kept)
    mix_effect = sum((w1[n] - w0[n]) * r0[n] for n in kept)
    rate_effect = sum(w1[n] * (r1[n] - r0[n]) for n in kept)
    total = k1 - k0
    numbers = {
        "kpi_base": k0,
        "kpi_now": k1,
        "total_change": total,
        "mix_effect": mix_effect,
        "rate_effect": rate_effect,
        "n_segments": len(kept),
        "n_skipped": skipped,
    }
    data = {
        "dimension": args.dimension,
        "skipped": skipped,
        "segments": [
            {"segment": n, "share_base_pct": w0[n] * 100, "share_now_pct": w1[n] * 100, "kpi_base": r0[n], "kpi_now": r1[n]}
            for n in sorted(kept)
        ],
    }
    if k0 <= 0 or abs(total) < ctx.spec.thresholds.tools.mix_near_zero_change * k0:
        reason = f"the KPI moved by {abs(total) / k0:.1%} of its baseline: too little to split" if k0 > 0 else "no baseline KPI"
        return Result(Status.INSUFFICIENT_DATA, reason, reason, numbers, data, (start, upto), sum_now, cut)
    mix_share = mix_effect / total
    numbers["mix_share_pct"] = pct(mix_share)
    numbers["rate_share_pct"] = pct(1 - mix_share)
    summary = (
        f"KPI {k1:.2%} against {k0:.2%} at baseline by {args.dimension}: {mix_share:.0%} of the change is the traffic mix, "
        f"{1 - mix_share:.0%} how segments convert"
    )
    return Result(Status.OK, "", summary, numbers, data, (start, upto), sum_now, cut)
