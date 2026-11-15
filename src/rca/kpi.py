"""`rca kpi`: the last final buckets of the KPI and its stage rates, straight from telemetry.db (plan step 3)."""

import sys
from datetime import datetime
from pathlib import Path

from rca.core.clock import RealClock
from rca.core.constants import LIMITS
from rca.telemetry import reader


def run(monitor: str, last: int, data_dir: Path, as_of: str | None, out=print) -> int:
    path = data_dir / "telemetry.db"
    if not path.exists():
        print(f"rca kpi: no {path}. Start the shop, or run `rca backfill` first.", file=sys.stderr)
        return 1
    if monitor != "all" and monitor not in reader.SERIES:
        print(f"rca kpi: unknown series {monitor!r}. One of: all, {', '.join(reader.SERIES)}.", file=sys.stderr)
        return 1
    names = list(reader.SERIES) if monitor == "all" else [monitor]
    now = datetime.fromisoformat(as_of) if as_of else RealClock().now()
    db = reader.open_read_only(path)
    try:
        found = reader.last_final_buckets(db, now, last, LIMITS.bucket_minutes, LIMITS.session_window_minutes)
    finally:
        db.close()
    out(f"{'bucket start (UTC)':<18} " + " ".join(f"{name:>24}" if monitor != "all" else f"{name[:12]:>12}" for name in names))
    for bucket in found:
        cells = []
        for name in names:
            value = bucket.value(name)
            text = "-" if value is None else (f"{value:,.0f}" if name == "sessions" else f"{value:.2%}")
            cells.append(f"{text:>24}" if monitor != "all" else f"{text:>12}")
        out(f"{bucket.start:%Y-%m-%d %H:%M}      " + " ".join(cells))
    return 0
