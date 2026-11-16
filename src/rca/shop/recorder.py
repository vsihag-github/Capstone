"""The telemetry recorder (plan step 3): where a real shop would count what its shoppers do.

The shop's own routes call this as things happen. It holds the counts of the last W + 2 minutes in memory (`Aggregates`) and
writes them every few seconds, so a minute that can still change is never read as final. A session is remembered only so that
later events can be counted under the minute and cell of its FIRST search (session-attributed), and for its cart; nothing about a
session is ever written.

Counts that belong to a session are only added while the session is still inside the window W: that is what lets a bucket's
session numbers be final W minutes after it closes.
"""

import threading
from collections import Counter
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timedelta

from rca.core.clock import Clock
from rca.shop.search import SearchResponse
from rca.shop.world import World
from rca.telemetry.aggregates import Aggregates, Cell
from rca.telemetry.changelog import QUIRK_INVENTORY_GAP
from rca.telemetry.schema import OTHER_ITEMS, TIMEOUT_BIN, hour_key, latency_bin, minute_key

SHOP = "shop"
SEARCH_SERVICE = "search"


@dataclass
class SessionState:
    cell: Cell
    started: datetime
    first_minute: str
    last_seen: datetime
    clicked: bool = False
    carted: bool = False


class Recorder:
    def __init__(self, world: World, tracked: Collection[int], clock: Clock | None = None):
        self.world, self.clock = world, clock or world.clock
        self.catalog, self.cfg = world.catalog, world.spec.shop.telemetry
        self.timeout_ms = world.spec.shop.latency.timeout_ms
        self.window = timedelta(minutes=world.spec.shop.time.session_window_minutes)
        self.keep = self.window + timedelta(minutes=2)  # minutes that can still change are held in memory
        self.idle = timedelta(minutes=self.cfg.session_idle_minutes)
        self.tracked = frozenset(int(p) for p in tracked)
        self.aggregates, self.sessions = Aggregates(), {}
        self._lock = threading.RLock()
        self._requests = 0
        self._errors_in_minute: tuple[str, int] = ("", 0)
        self._logs: list[tuple[str, str, str, str]] = []
        self._checkout: Counter[tuple[str, str, str]] = Counter()
        world.telemetry.load_aggregates(
            self.aggregates, minute_key(self.clock.now() - self.keep)
        )  # a restart carries on counting

    # ---- the events ----------------------------------------------------------------------------------------------------------
    def search(self, session_id: str, query_id: int, device: str, response: SearchResponse | None, now: datetime | None = None):
        """A search, answered (`response`) or given up on (None, a timeout). The first search of a session starts it."""
        now = now or self.clock.now()
        row = self.catalog.query_row[query_id]
        category = self.catalog.query_category[row]
        minute = minute_key(now)
        with self._lock:
            session = self._session(session_id, now)
            if session is None:
                cell = (self.catalog.query_type[row], category, device)
                session = self.sessions[session_id] = SessionState(cell, now, minute, now)
                self.aggregates.add(minute, cell, "sess_started")
            session.last_seen = now
            self.aggregates.add(minute, session.cell, "ev_searches")
            if response is None:
                self.aggregates.add(minute, session.cell, "ev_timeouts")
                self.aggregates.add_latency(minute, category, TIMEOUT_BIN)
                self._log(now, "ERROR", SEARCH_SERVICE, f"search timed out: query={query_id} device={device}", error=True)
                return
            self.aggregates.add_latency(minute, category, int(latency_bin(response.elapsed_ms, self.timeout_ms)))
            hour = hour_key(now)
            for hit in response.hits:
                item = hit.product_id if hit.product_id in self.tracked else OTHER_ITEMS
                self.aggregates.add_item(hour, item, "impressions")
                if not hit.available:
                    self.aggregates.add_item(hour, item, "unavailable_impressions")
            self._log(now, "INFO", SEARCH_SERVICE, f"GET /shop/search 200 {response.elapsed_ms:.0f}ms query={query_id}")

    def click(self, session_id: str, product_id: int, now: datetime | None = None) -> None:
        self._after_search(session_id, product_id, "ev_clicks", "sess_click", "clicks", "clicked", now)

    def cart(self, session_id: str, product_id: int, now: datetime | None = None) -> None:
        self._after_search(session_id, product_id, "ev_carts", "sess_atc", "carts", "carted", now)

    def checkout_start(self, session_id: str, now: datetime | None = None) -> None:
        self._event(session_id, "ev_checkout_starts", now)

    def promo_code_error(self, session_id: str, code: str | None = None, expired: bool = False,
                         now: datetime | None = None) -> None:
        moment = now or self.clock.now()
        self._event(session_id, "ev_promo_code_errors", moment)
        if code is not None:
            self._observe(session_id, "promo_error", code, moment)
            if expired:
                self._observe(session_id, "promo_expired", code, moment)

    def cart_fee(self, session_id: str, charged: bool, now: datetime | None = None) -> None:
        self._observe(session_id, "cart_fee", "charged" if charged else "free", now or self.clock.now())

    def order(self, session_id: str, now: datetime | None = None) -> None:
        self._event(session_id, "ev_orders", now)

    def payment_failure(self, session_id: str, route: str | None = None, now: datetime | None = None) -> None:
        moment = now or self.clock.now()
        self._event(session_id, "ev_payment_failures", moment)
        if route is not None:
            self._observe(session_id, "payment_failure", route, moment)
        self._log(moment, "ERROR", "payment", "payment failed", error=True)

    def payment_attempt(self, session_id: str, route: str, now: datetime | None = None) -> None:
        self._observe(session_id, "payment_attempt", route, now or self.clock.now())

    def _observe(self, session_id: str, metric: str, dimension: str, now: datetime) -> None:
        with self._lock:
            if self._session(session_id, now) is not None:
                self._checkout[minute_key(now), metric, dimension] += 1

    def error(self, session_id: str, message: str, now: datetime | None = None) -> None:
        """A request the shop could not serve (a server error): counted, and always logged up to the per-minute cap."""
        self._event(session_id, "ev_errors", now)
        self._log(now or self.clock.now(), "ERROR", SHOP, message, error=True)

    # ---- writing -------------------------------------------------------------------------------------------------------------
    def flush(self, now: datetime | None = None) -> list[str]:
        """Write the counts, forget minutes that can no longer change and idle sessions; return those session ids."""
        now = now or self.clock.now()
        with self._lock:
            self.world.telemetry.flush_aggregates(self.aggregates, now)
            if self._checkout:
                self.world.telemetry.add_checkout_observations(
                    [(minute, metric, dimension, n) for (minute, metric, dimension), n in self._checkout.items()]
                )
                self._checkout.clear()
            if self._logs:
                self.world.telemetry.add_logs(self._logs)
                self._logs.clear()
            self.aggregates.evict_before(minute_key(now - self.keep))
            expired = [sid for sid, session in self.sessions.items() if now - session.last_seen > self.idle]
            for session_id in expired:
                del self.sessions[session_id]
            self._snapshot_if_due(now)
        return expired

    def _snapshot_if_due(self, now: datetime) -> None:
        """Once an hour: the share of unavailable items and the price index, as the shop stands at that moment."""
        hour, telemetry = hour_key(now), self.world.telemetry
        if telemetry.ingest_value("last_snapshot_hour") == hour:
            return
        gap = telemetry.quirk_covers(QUIRK_INVENTORY_GAP, now)
        telemetry.write_hourly(hour, self.world.category_stats(), with_availability=not gap)

    # ---- inside --------------------------------------------------------------------------------------------------------------
    def _session(self, session_id: str, now: datetime) -> SessionState | None:
        session = self.sessions.get(session_id)
        if session is not None and now - session.last_seen > self.idle:
            return None  # long gone: the next search is a new visit
        return session

    def _after_search(self, session_id, product_id, event_field, session_field, item_field, flag, now) -> None:
        now = now or self.clock.now()
        minute, hour = minute_key(now), hour_key(now)
        with self._lock:
            session = self._session(session_id, now)
            if session is None:
                return  # a click or a cart with no search before it has no cell to count under
            session.last_seen = now
            self.aggregates.add(minute, session.cell, event_field)
            item = int(product_id) if int(product_id) in self.tracked else OTHER_ITEMS
            self.aggregates.add_item(hour, item, item_field)
            if not getattr(session, flag) and now - session.started <= self.window:
                setattr(session, flag, True)
                self.aggregates.add(session.first_minute, session.cell, session_field)

    def _event(self, session_id: str, field: str, now: datetime | None) -> None:
        now = now or self.clock.now()
        with self._lock:
            session = self._session(session_id, now)
            if session is None:
                return
            session.last_seen = now
            self.aggregates.add(minute_key(now), session.cell, field)

    def _log(self, now: datetime, level: str, service: str, message: str, error: bool = False) -> None:
        """One request in `log_sample_every`, and every error up to `log_errors_per_minute` a minute."""
        self._requests += 1
        if error:
            minute, count = self._errors_in_minute
            count = count + 1 if minute == minute_key(now) else 1
            self._errors_in_minute = (minute_key(now), count)
            if count > self.cfg.log_errors_per_minute:
                return
        elif self._requests % self.cfg.log_sample_every:
            return
        self._logs.append((now.isoformat(timespec="seconds"), level, service, message))
