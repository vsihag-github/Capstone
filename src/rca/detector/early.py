"""Five-minute provisional KPI check after a public operator episode.

This never creates a final detector alarm: session-attributed outcomes can still
arrive later. The normal CUSUM and fresh-data re-test remain the diagnosis gates.
"""

from datetime import datetime, timedelta

from rca.core.constants import LIMITS
from rca.detector.cusum import shortfall_z
from rca.detector.engine import Detector
from rca.telemetry import reader

EARLY_MINUTES = LIMITS.bucket_minutes
MIN_SESSIONS = 200
MIN_RELATIVE_DROP = 0.15
MIN_Z = 1.645  # one-sided 95%: episode-only early warning, not the calibrated final CUSUM


def check(detector: Detector, injected_at: datetime, now: datetime) -> dict | None:
    """Score the latest complete five post-injection minutes, retrying on each tick until an alarm."""
    injected = reader.naive_utc(injected_at)
    first = injected.replace(second=0, microsecond=0)
    if injected > first:
        first += timedelta(minutes=1)
    # An open episode is not proof of a drop. Only published, complete minutes count.
    flushed = detector.db.execute("SELECT value FROM ingest_status WHERE key='last_flush'").fetchone()
    if not flushed:
        return None
    end = min(reader.naive_utc(now), reader.naive_utc(datetime.fromisoformat(flushed[0]))).replace(second=0, microsecond=0)
    start = end - timedelta(minutes=EARLY_MINUTES)
    if start < first:
        return None
    low, high = start.strftime("%Y-%m-%dT%H:%M"), end.strftime("%Y-%m-%dT%H:%M")
    rows = detector.db.execute(
        "SELECT qtype,category,device,SUM(sess_started),SUM(sess_atc) FROM minute_agg "
        "WHERE minute >= ? AND minute < ? GROUP BY qtype,category,device", (low, high),
    ).fetchall()
    present = detector.db.execute(
        "SELECT COUNT(DISTINCT minute) FROM minute_agg WHERE minute >= ? AND minute < ?",
        (low, high),
    ).fetchone()[0]
    if present < EARLY_MINUTES:
        return None
    counts = {(query, category, device): (n, x) for query, category, device, n, x in rows}
    best = None
    for monitor in detector.monitors:
        if monitor.is_stage:
            continue
        n = x = 0
        for cell, selected in zip(detector.cells, monitor.mask(detector.cells), strict=True):
            if selected:
                observed, converted = counts.get(cell, (0, 0))
                n += observed or 0
                x += converted or 0
        if n < MIN_SESSIONS:
            continue
        rate = detector.baselines.rates_at(reader.floor_to(start, LIMITS.bucket_minutes))[monitor.name]
        if rate is None:
            continue
        drop = 1 - x / (n * rate.p0)
        z = shortfall_z(n, x, rate.p0, rate.n_base)
        if drop >= MIN_RELATIVE_DROP and z >= MIN_Z and (best is None or z > best["z"]):
            best = {"monitor": monitor.name, "start": start.isoformat(), "end": end.isoformat(),
                    "sessions": n, "drop": round(drop, 4), "z": round(z, 4)}
    return best
