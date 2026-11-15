"""The storefront's event sink and the live funnel readout (plan step 2).

In this step events go to memory only. Step 3 connects the same `record` calls to the telemetry writer. A "session" is one
browser cookie. The funnel here is a readout for the person using the page, not telemetry: the latest bucket is marked
provisional because it is still filling.
"""

import threading
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from rca.core.clock import Clock

DEMO_USER = "demo-user"
SEARCH, CLICK, ADD_TO_CART, ADD_TO_CART_BLOCKED = "search", "click", "add_to_cart", "add_to_cart_blocked"
EventType = Literal["search", "click", "add_to_cart", "add_to_cart_blocked"]
MAX_EVENTS = 100_000
BUCKETS_SHOWN = 12


@dataclass(frozen=True)
class ShopEvent:
    ts: datetime
    session_id: str
    type: EventType
    source: str
    device: str = "web"
    query_id: int | None = None
    product_id: int | None = None
    position: int | None = None


class EventSink:
    def __init__(self, clock: Clock, bucket_minutes: int, max_events: int = MAX_EVENTS):
        self.clock, self.bucket_minutes = clock, bucket_minutes
        self._events: deque[ShopEvent] = deque(maxlen=max_events)
        self._lock = threading.Lock()

    def record(self, session_id: str, type: EventType, source: str = DEMO_USER, **fields) -> ShopEvent:
        event = ShopEvent(self.clock.now(), session_id, type, source, **fields)
        with self._lock:
            self._events.append(event)
        return event

    def events(self) -> list[ShopEvent]:
        with self._lock:
            return list(self._events)

    def funnel_live(self) -> dict:
        """The last hour in buckets: sessions, searches, clicks, carts and the KPI (carts per session with a search).

        The bucket that is still filling is marked provisional."""
        now = self.clock.now()
        step = timedelta(minutes=self.bucket_minutes)
        current = now.replace(minute=now.minute - now.minute % self.bucket_minutes, second=0, microsecond=0)
        starts = [current - step * back for back in range(BUCKETS_SHOWN - 1, -1, -1)]
        events = self.events()
        rows = [self._bucket(start, start + step, events, provisional=start + step > now) for start in starts]
        return {"bucket_minutes": self.bucket_minutes, "buckets": rows, "latest": rows[-1]}

    @staticmethod
    def _bucket(start: datetime, end: datetime, events: list[ShopEvent], provisional: bool) -> dict:
        inside = [e for e in events if start <= e.ts < end]
        searched = {e.session_id for e in inside if e.type == SEARCH}
        carted = {e.session_id for e in inside if e.type == ADD_TO_CART}
        count = lambda kind: sum(1 for e in inside if e.type == kind)  # noqa: E731
        return {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "sessions": len({e.session_id for e in inside}),
            "searches": count(SEARCH),
            "clicks": count(CLICK),
            "carts": count(ADD_TO_CART),
            "kpi": len(carted & searched) / len(searched) if searched else None,
            "provisional": provisional,
        }
