"""The funnel tools (plan step 5): kpi_timeseries, funnel_compare and segment_breakdown.

A number named `<x>_change_pct` is the adverse change: positive when the rate fell. Statistics use final buckets only; a bucket
that is not final yet may be shown in `data` for a chart, and then `provisional` is set. A rate that cannot be computed (too few
events) is left out of `numbers` and named in `data["skipped"]` with the reason, and is never zero.
"""

from datetime import datetime, timedelta
from typing import Literal

import numpy as np

from rca.core.constants import LIMITS, SLICE_DIMENSIONS
from rca.detector.cusum import shortfall_z
from rca.detector.engine import Detector
from rca.detector.monitors import COLUMN_OF, Monitor
from rca.telemetry import reader
from rca.tools.base import (
    Dimension,
    Result,
    Slice,
    Status,
    ToolContext,
    WindowArgs,
    pct,
    round_sig,
    tool,
)
from rca.tools.stats import (
    RATES,
    compare,
    final_part,
    inconsistency,
    make_baselines,
    moved,
    pooled_baseline,
    rate_monitor,
    read_window,
    totals,
)

VALUE_KEY = {  # the name each rate's value goes under in `numbers`
    "click_share": "click_share",
    "cart_per_click": "cart_per_click",
    "checkout_start": "checkout_start_rate",
    "checkout_completion": "checkout_completion_rate",
}


def _floor(ctx: ToolContext, session_attributed: bool) -> tuple[int, str]:
    """The least that makes a rate worth testing, and what is being counted."""
    if session_attributed:
        return ctx.spec.thresholds.insufficient_data.min_sessions, "sessions"
    return ctx.spec.thresholds.stages.min_monitor_count, "events"


def estimate_onset(ctx: ToolContext, monitor: Monitor) -> tuple[datetime | None, str]:
    """When the shortfall began, by the detector's own back-track: the onset of its latest alarm, or the start of the run of
    shortfalls it is in now. It looks at the last 48 hours (what the engine replays) and returns (onset, how it was found)."""
    engine = Detector(ctx.telemetry, ctx.spec.thresholds, [monitor], ctx.cells, ctx.excluded)
    alarms = [d for d in engine.process(ctx.as_of) if d.alarm]
    if alarms:
        return alarms[-1].alarm.onset, f"the alarm of {alarms[-1].bucket_start:%H:%M}"
    run = engine.view()[monitor.name].cusum.run_start
    return (run, "a run of shortfalls, no alarm") if run else (None, "no sustained shortfall in the last 48 hours")


# ---------------------------------------------------------------------------------------------------------- kpi_timeseries
class KpiArgs(WindowArgs):
    slice: Slice = "all"


@tool("kpi_timeseries", KpiArgs)
def kpi_timeseries(ctx: ToolContext, args: KpiArgs) -> Result:
    monitor = ctx.monitors[args.slice]
    start, end = ctx.window(args.start, args.end)
    table = read_window(ctx, start, end)
    if not table.present.any():
        return Result.without(Status.NO_DATA, "there is no telemetry in the window", (start, end))
    baselines = make_baselines(ctx, [monitor])
    mask = baselines.masks[monitor.name]
    n, x = table.series(monitor, mask)
    missing = table.missing(ctx.spec.thresholds.gap_rules.min_minutes_present)
    floor, unit = _floor(ctx, monitor.session_attributed)
    width = timedelta(minutes=LIMITS.bucket_minutes)
    rows, final_count = [], 0
    for i in range(table.size):
        first = table.bucket_start(i)
        final = reader.is_final(first + width, ctx.as_of, LIMITS.session_window_minutes, monitor.session_attributed)
        final_count += final
        rate = baselines.rates_at(first)[monitor.name]
        scored = rate is not None and not missing[i] and n[i] >= ctx.spec.thresholds.stages.min_monitor_count
        rows.append(
            {
                "start": first.isoformat(timespec="minutes"),
                "n": int(n[i]),
                "x": int(x[i]),
                "value": None if missing[i] or not n[i] else round_sig(x[i] / n[i]),
                "baseline": None if rate is None else round_sig(rate.p0),
                "z": round_sig(shortfall_z(int(n[i]), int(x[i]), rate.p0, rate.n_base)) if scored else None,
                "final": bool(final),
                "missing": bool(missing[i]),
            }
        )
    onset, how = estimate_onset(ctx, monitor)
    data = {
        "slice": args.slice,
        "unit": unit,
        "buckets": rows,
        "onset_estimate": onset and onset.isoformat(timespec="minutes"),
        "onset_basis": how,
    }
    provisional = final_count < table.size
    if not final_count:
        return Result.without(
            Status.NO_DATA,
            "no bucket in the window is final yet: the data is still settling",
            (start, end),
            data=data,
            provisional=True,
        )
    final = final_part(table, final_count)
    counts = totals(final, mask)
    problem = inconsistency(counts, ctx.spec.thresholds.stages.min_monitor_count)
    if problem:
        return Result.without(Status.INCONSISTENT, problem, (start, end), data=data, provisional=provisional)
    seen = compare(ctx, baselines, monitor, final)
    if seen.n < floor:
        return Result.without(
            Status.INSUFFICIENT_DATA,
            f"only {seen.n} {unit} in the final buckets of the window",
            (start, end),
            data=data,
            n_sessions=seen.n,
            provisional=provisional,
        )
    name = monitor.metric
    numbers = {
        f"{name}_window": seen.rate,
        f"{name}_baseline": seen.expected_rate,
        "sessions" if monitor.session_attributed else "events": seen.n,
        "buckets_final": final_count,
        "buckets_missing": seen.missing_buckets,
    }
    for key, value in ((f"{name}_change_pct", pct(seen.adverse_change)), (f"{name}_p_value", seen.p_value)):
        if value is not None:
            numbers[key] = value
    if onset:
        numbers["onset_minutes_before_end"] = (end - onset).total_seconds() / 60
    label = monitor.slice_label
    summary = (
        f"{label}: {name.replace('_', ' ')} {seen.rate:.2%}, baseline {seen.expected_rate:.2%}, {moved(seen.adverse_change)}"
    )
    if onset:
        summary += f"; shortfall began about {onset:%H:%M} UTC"
    return Result(Status.OK, "", summary, numbers, data, (start, end), n_sessions=seen.n, provisional=provisional)


# ---------------------------------------------------------------------------------------------------------- funnel_compare
class FunnelArgs(WindowArgs):
    slice: Slice = "all"


@tool(
    "funnel_compare",
    FunnelArgs,
    provides=(
        "click_share_change_pct",
        "cart_per_click_change_pct",
        "checkout_start_change_pct",
        "checkout_completion_change_pct",
        "click_share_p_value",
        "checkout_start_p_value",
        "checkout_completion_p_value",
    ),
)
def funnel_compare(ctx: ToolContext, args: FunnelArgs) -> Result:
    slice_monitor = ctx.monitors[args.slice]
    start, end = ctx.window(args.start, args.end)
    monitors = {name: rate_monitor(slice_monitor.where, name, args.slice) for name in RATES if name != "kpi"}
    baselines = make_baselines(ctx, list(monitors.values()))
    mask = baselines.masks[monitors["click_share"].name]
    numbers: dict[str, float] = {}
    skipped, rates, notes = [], {}, []
    provisional, n_sessions = False, None
    tables = {}
    for attributed in (True, False):  # session counts and event counts settle at different times
        _, upto, cut = ctx.clip_to_final(start, end, attributed)
        provisional = provisional or cut
        tables[attributed] = read_window(ctx, start, upto) if upto > start else None
    if tables[True] is None and tables[False] is None:
        return Result.without(
            Status.NO_DATA, "no bucket in the window is final yet: the data is still settling", (start, end), provisional=True
        )
    if not any(t is not None and t.present.any() for t in tables.values()):
        return Result.without(Status.NO_DATA, "there is no telemetry in the window", (start, end), provisional=provisional)
    for name, monitor in monitors.items():
        table = tables[monitor.session_attributed]
        floor, unit = _floor(ctx, monitor.session_attributed)
        if table is None:
            skipped.append({"rate": name, "reason": "no final bucket yet"})
            continue
        problem = inconsistency(totals(table, mask), ctx.spec.thresholds.stages.min_monitor_count)
        if problem:
            return Result.without(Status.INCONSISTENT, problem, (start, end), provisional=provisional)
        seen = compare(ctx, baselines, monitor, table)
        if name == "click_share":
            n_sessions = seen.n
        if seen.n < floor:
            skipped.append({"rate": name, "reason": f"only {seen.n} {unit}"})
            continue
        numbers[VALUE_KEY[name]] = seen.rate
        numbers[f"{VALUE_KEY[name]}_base"] = seen.expected_rate
        for key, value in ((f"{name}_change_pct", pct(seen.adverse_change)), (f"{name}_p_value", seen.p_value)):
            if value is not None:
                numbers[key] = value
        rates[name] = {
            "n": seen.n,
            "x": seen.x,
            "rate": seen.rate,
            "baseline": seen.expected_rate,
            "change_pct": pct(seen.adverse_change),
            "p_value": seen.p_value,
        }
        if seen.missing_buckets:
            notes.append(f"{name}: {seen.missing_buckets} buckets left out for missing data")
    # searches per session: counted partly per event and partly per session, so compared with its own baseline and not tested
    if tables[True] is not None and n_sessions:
        now = totals(tables[True], mask)
        base, _ = pooled_baseline(ctx, start, min(end, ctx.final_end(True)), mask)
        if base["sess_started"] and base["ev_searches"] and now["sess_started"]:
            ratio, expected = now["ev_searches"] / now["sess_started"], base["ev_searches"] / base["sess_started"]
            numbers.update(
                {
                    "searches_per_session": ratio,
                    "searches_per_session_base": expected,
                    "searches_per_session_change_pct": (expected - ratio) / expected * 100,
                }
            )
    if not rates:
        return Result.without(
            Status.INSUFFICIENT_DATA,
            "; ".join(f"{s['rate']}: {s['reason']}" for s in skipped),
            (start, end),
            data={"skipped": skipped},
            n_sessions=n_sessions,
            provisional=provisional,
        )
    parts = [
        f"{name.replace('_', ' ')} {moved(info['change_pct'] / 100 if info['change_pct'] is not None else None)}"
        for name, info in rates.items()
    ]
    summary = f"{slice_monitor.slice_label}: " + ", ".join(parts)
    data = {"slice": args.slice, "rates": rates, "skipped": skipped, "notes": notes}
    return Result(Status.OK, "", summary, numbers, data, (start, end), n_sessions, provisional)


# ---------------------------------------------------------------------------------------------------------- segment_breakdown
class SegmentArgs(WindowArgs):
    dimension: Dimension
    stage: Literal["kpi", "checkout_start", "checkout_completion"] = "kpi"


@tool("segment_breakdown", SegmentArgs, provides=("max_segment_fall_pct", "max_segment_share_pct", "max_segment_fall_p_value"))
def segment_breakdown(ctx: ToolContext, args: SegmentArgs) -> Result:
    start, end = ctx.window(args.start, args.end)
    attributed = RATES[args.stage][2]
    _, upto, cut = ctx.clip_to_final(start, end, attributed)
    if upto <= start:
        return Result.without(
            Status.NO_DATA, "no bucket in the window is final yet: the data is still settling", (start, end), provisional=True
        )
    table = read_window(ctx, start, upto)
    if not table.present.any():
        return Result.without(Status.NO_DATA, "there is no telemetry in the window", (start, upto), provisional=cut)
    column = COLUMN_OF[args.dimension]
    monitors = {
        value: rate_monitor(((column, value),), args.stage, f"{args.dimension}:{value}")
        for value in SLICE_DIMENSIONS[args.dimension]
    }
    baselines = make_baselines(ctx, list(monitors.values()))
    problem = inconsistency(totals(table, np.ones(len(ctx.cells), dtype=bool)), ctx.spec.thresholds.stages.min_monitor_count)
    if problem:
        return Result.without(Status.INCONSISTENT, problem, (start, upto), provisional=cut)
    floor = ctx.spec.thresholds.stages.min_monitor_count
    seen, skipped = {}, []
    for value, monitor in monitors.items():
        comparison = compare(ctx, baselines, monitor, table)
        if comparison.n < floor:
            skipped.append({"value": value, "reason": f"only {comparison.n} observations"})
        else:
            seen[value] = comparison
    if not seen:
        return Result.without(
            Status.INSUFFICIENT_DATA,
            f"no {args.dimension} has {floor} observations in the window",
            (start, upto),
            data={"skipped": skipped},
            provisional=cut,
        )
    total_n = sum(c.n for c in seen.values())
    shortfalls = {value: max(0.0, c.expected - c.x) for value, c in seen.items()}
    total_shortfall = sum(shortfalls.values())
    rules = ctx.spec.thresholds.signals
    large_floor = rules["mix.segment_rates_flat"]["segment_min_traffic_share"]
    concentrated_at = rules["latency.drop_is_broad"]["contradicts_min_segment_share"]
    rows = []
    for value, c in seen.items():
        rows.append(
            {
                "value": value,
                "n": c.n,
                "rate": c.rate,
                "baseline": c.expected_rate,
                "change_pct": pct(c.adverse_change),
                "p_value": c.p_value,
                "traffic_share_pct": c.n / total_n * 100,
                "shortfall_share_pct": shortfalls[value] / total_shortfall * 100 if total_shortfall else 0.0,
            }
        )
    large = [r for r in rows if r["traffic_share_pct"] / 100 >= large_floor and r["change_pct"] is not None]
    numbers: dict[str, float] = {
        "n_segments": len(rows),
        "n_skipped": len(skipped),
        "max_segment_share_pct": max((r["shortfall_share_pct"] for r in rows), default=0.0),
    }
    if large:
        worst = max(large, key=lambda r: r["change_pct"])
        numbers["max_segment_fall_pct"] = worst["change_pct"]
        if worst["p_value"] is not None:
            numbers["max_segment_fall_p_value"] = worst["p_value"]
    top = max(rows, key=lambda r: r["shortfall_share_pct"])
    concentrated = top["value"] if total_shortfall and top["shortfall_share_pct"] / 100 >= concentrated_at else None
    share = f"{top['shortfall_share_pct']:.0f}%"
    verdict = (
        f"concentrated in {concentrated} ({share} of the shortfall)"
        if concentrated
        else f"no single {args.dimension} explains most of the shortfall (largest: {top['value']}, {share})"
    )
    summary = f"{args.stage.replace('_', ' ')} by {args.dimension}: {verdict}"
    data = {"dimension": args.dimension, "stage": args.stage, "segments": rows, "skipped": skipped, "concentrated": concentrated}
    return Result(Status.OK, "", summary, numbers, data, (start, upto), total_n if attributed else None, cut)
