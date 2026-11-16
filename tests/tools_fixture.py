"""A tiny hand-made telemetry.db with exact known numbers (plan step 5, section 3), for exact-value tests of the tools.

Two cells carry traffic, with constant counts every minute for eight days: apparel on the web (A) and toys on the web (B). On the
last day, from 12:00 to 15:00, apparel's add-to-cart steps are halved (its click and checkout-start rates are unchanged), so every
expected number can be worked out by hand:

    A per minute  100 sessions, 40 with a click, 10 with a cart       KPI 10%, click share 40%, cart per click 25%
                  20 carts, 10 checkout starts, 8 orders              checkout start 50%, completion 80%
    B per minute  200 sessions, 60 with a click, 10 with a cart       KPI 5%
                  20 carts, 10 checkout starts, 8 orders
    A in the fault: 5 sessions with a cart, 10 carts, 5 starts, 4 orders   (KPI 5%, cart per click 12.5%)

The tables run to the end of the last day although the as-of time is 16:00, so a test can prove nothing after it is returned.
"""

import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from rca.core.clock import FakeClock
from rca.core.spec import load_spec
from rca.telemetry.changelog import TelemetryDb
from rca.telemetry.schema import MINUTE_FIELDS, minute_key
from rca.tools.base import IncidentContext, ToolContext

SPEC = load_spec()
START = datetime(2026, 1, 1)  # naive UTC, as the tables hold it
TODAY = START + timedelta(days=7)
AS_OF = TODAY + timedelta(hours=16)
FAULT_START, FAULT_END = TODAY + timedelta(hours=12), TODAY + timedelta(hours=15)
A, B = ("head", "apparel", "web"), ("head", "toys", "web")

BASE_A = {
    "sess_started": 100, "sess_click": 40, "sess_atc": 10,
    "ev_searches": 150, "ev_clicks": 40, "ev_carts": 20, "ev_checkout_starts": 10, "ev_orders": 8,
}  # fmt: skip
BASE_B = {
    "sess_started": 200, "sess_click": 60, "sess_atc": 10,
    "ev_searches": 300, "ev_clicks": 60, "ev_carts": 20, "ev_checkout_starts": 10, "ev_orders": 8,
}  # fmt: skip
FAULT_A = {**BASE_A, "sess_atc": 5, "ev_carts": 10, "ev_checkout_starts": 5, "ev_orders": 4}
# traffic shifted from A to B, each cell converting exactly as before (a pure mix change): 100/200 sessions become 60/240
SHIFT_A = {"sess_started": 60, "sess_click": 24, "sess_atc": 6, "ev_searches": 90, "ev_clicks": 24, "ev_carts": 12,
           "ev_checkout_starts": 6, "ev_orders": 5}  # fmt: skip
SHIFT_B = {"sess_started": 240, "sess_click": 72, "sess_atc": 12, "ev_searches": 360, "ev_clicks": 72, "ev_carts": 24,
           "ev_checkout_starts": 12, "ev_orders": 10}  # fmt: skip


def _row(minute: datetime, cell: tuple[str, str, str], counts: dict) -> tuple:
    return (minute_key(minute), *cell, *(round(counts.get(field, 0)) for field in MINUTE_FIELDS))


def build(
    folder: Path,
    a_today: dict | None = FAULT_A,
    b_today: dict | None = None,
    extra: Callable[[TelemetryDb], None] | None = None,
) -> Path:
    """The data folder: telemetry.db with the hand-made minutes, then whatever `extra` publishes (changes, artifacts ...)."""
    folder.mkdir(parents=True, exist_ok=True)
    telemetry = TelemetryDb(folder / "telemetry.db", FakeClock(AS_OF.replace(tzinfo=UTC)))
    rows, minute = [], START
    while minute < TODAY + timedelta(days=1):
        in_fault = FAULT_START <= minute < FAULT_END
        rows.append(_row(minute, A, (a_today or BASE_A) if in_fault else BASE_A))
        rows.append(_row(minute, B, (b_today or BASE_B) if in_fault else BASE_B))
        minute += timedelta(minutes=1)
    with sqlite3.connect(folder / "telemetry.db") as db:
        db.executemany(f"INSERT INTO minute_agg VALUES (?, ?, ?, ?, {', '.join('?' * len(MINUTE_FIELDS))})", rows)
    if extra:
        extra(telemetry)
    telemetry.close()
    return folder


def context(folder: Path, as_of: datetime = AS_OF, onset: datetime | None = FAULT_START, **more) -> ToolContext:
    incident = IncidentContext(onset=onset, trigger_bucket=onset, slices=("category:apparel",), started=onset)
    return ToolContext.open(folder, SPEC, as_of, incident, **more)


def utc(moment: datetime) -> datetime:
    return moment.replace(tzinfo=UTC)
