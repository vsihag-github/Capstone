"""Re-test a detector drop only on complete, final buckets after its trigger bucket."""

from dataclasses import dataclass
from datetime import timedelta

from rca.core.constants import LIMITS
from rca.detector.monitors import build_monitors
from rca.telemetry import reader
from rca.tools import ToolContext
from rca.tools.stats import compare, make_baselines, read_window


@dataclass(frozen=True)
class Retest:
    status: str  # waiting, unavailable, confirmed, recovered or not_yet_confirmable
    monitor: str | None
    start: str | None
    end: str | None
    z: float | None = None
    relative_drop: float | None = None
    n: int = 0
    missing_buckets: int = 0
    reason: str = ""


def run(ctx: ToolContext) -> Retest:
    """Do not score trigger data or treat a missing bucket as a recovery."""
    trigger = ctx.incident.trigger_bucket
    if trigger is None:
        return Retest("unavailable", None, None, None, reason="no detector trigger bucket; human-report re-test not implemented")
    monitors = {monitor.name: monitor for monitor in build_monitors(ctx.spec.thresholds)}
    name = next((name for name in ctx.incident.slices if name in monitors), None)
    if name is None:
        return Retest("unavailable", None, None, None, reason="primary monitor is unavailable")
    monitor = monitors[name]
    start = reader.naive_utc(trigger) + timedelta(minutes=LIMITS.bucket_minutes)
    end = min(ctx.final_end(monitor.session_attributed), start + timedelta(minutes=2 * LIMITS.bucket_minutes))
    if end <= start:
        return Retest("waiting", name, start.isoformat(), None, reason="waiting for the first post-trigger bucket to settle")
    table = read_window(ctx, start, end)
    baseline = make_baselines(ctx, [monitor])
    measurement = compare(ctx, baseline, monitor, table)
    n, z, drop = measurement.n, measurement.z, measurement.adverse_change
    unavailable = bool(measurement.missing_buckets or measurement.hours_without_baseline or not n or z is None)
    if unavailable:
        status, reason = "unavailable", "post-trigger buckets have missing data, no baseline, or no observations"
    elif z >= ctx.spec.thresholds.retest.confirm_z and drop is not None and drop >= ctx.spec.thresholds.retest.min_drop:
        status, reason = "confirmed", "fresh final data confirms the drop"
    elif z < ctx.spec.thresholds.retest.recovered_z:
        status, reason = "recovered", "fresh final data does not confirm the drop"
    elif end < start + timedelta(minutes=2 * LIMITS.bucket_minutes):
        status, reason = "waiting", "first bucket is not decisive; waiting for a second final bucket"
    else:
        status, reason = "not_yet_confirmable", "fresh final data does not reach confirmation threshold"
    return Retest(status, name, start.isoformat(), end.isoformat(), z, drop, n, measurement.missing_buckets, reason)
