"""The backfill (plan step 3): the same shoppers as the live simulator, a batch at a time, with no waiting and no HTTP.

`Backfill.run` takes the stretches of time to simulate (a `Segment` is a stretch during which the shop is in one state: a ranker,
stock, prices, a traffic mix, a response time, a delivery policy, a payment route) and writes the same counts the live recorder
writes, into the same `Aggregates`. The behaviour comes from `rca.simulator.behaviour`, the one module the live path also uses:
this module only draws every shopper's choices for a whole hour at once and puts them on a timeline.

How it mirrors a live shopper: the searches of a session are spaced by the same think times, and a search that follows a click is
later by the click and cart waits; searches, clicks and carts after the session window W are dropped; after the first cart the
checkout steps follow (and are not cut off by W). Every event is counted in the minute it happens, so the event-attributed counts
fall in later minutes than the sessions that caused them, exactly as live. What it leaves out, for speed: the search's own
response time is not added to the timeline (about 0.15 s in a 300 s window).

A fixed seed gives the same tables: each hour's draws come from a stream made from the seed and the hour.
"""

import json
from collections.abc import Callable, Collection
from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np

from rca.core.constants import CATEGORIES
from rca.core.ranking import Catalog
from rca.core.spec import Spec
from rca.shop.world import World
from rca.simulator import behaviour as bh
from rca.telemetry.aggregates import Aggregates
from rca.telemetry.schema import OTHER_ITEMS, TIMEOUT_BIN, hour_key, latency_bin, minute_key

BINS = TIMEOUT_BIN + 1


@dataclass(frozen=True)
class Segment:
    """A stretch of time in which the shop does not change."""

    start: datetime
    end: datetime
    tables: bh.StateTables
    mix: dict[str, dict[str, float]]
    device_factors: dict[str, tuple[float, float]]
    latency_factor: float
    delivery_threshold: float
    delivery_fee: float
    payment_failure: float
    promo_order_share: float
    promo_leave_share: float
    promo_ended: bool
    stats: dict[str, dict[str, float]]  # the hourly snapshot (availability and prices) while the shop is like this


def segment_from_world(world: World, start: datetime, end: datetime, tables: bh.StateTables | None = None) -> Segment:
    """The shop as it stands right now, as a segment from `start` to `end`."""
    settings = {category: world.settings_for(category) for category in CATEGORIES}
    tables = tables or bh.compute_state(
        world.catalog, world.spec, settings, world.unavailable.copy(), dict(world.price_multiplier), world.promo_discount.copy()
    )
    code = world.promo_code()
    return Segment(
        start=start,
        end=end,
        tables=tables,
        mix=world.traffic_mix or world.spec.shop.mix.dimensions(),
        device_factors=dict(world.device_factors),
        latency_factor=world.latency_factor("search"),
        delivery_threshold=world.delivery_threshold,
        delivery_fee=world.delivery_fee_amount,
        payment_failure=world.payment_failure_probability(),
        promo_order_share=code["order_share"],
        promo_leave_share=code["leave_share"],
        promo_ended=world.promo_code_expired(),
        stats=world.category_stats(),
    )


def state_fingerprint(world: World) -> tuple:
    """Everything `segment_from_world` reads, in a comparable form: two moments with the same fingerprint are the same segment.
    Keep this beside `segment_from_world`, so adding a field to one is a prompt to add it to the other."""
    code = world.promo_code()
    return (
        tuple(tuple(sorted(world.settings_for(category).items())) for category in CATEGORIES),
        world.unavailable.tobytes(),
        tuple(sorted(world.price_multiplier.items())),
        world.promo_discount.tobytes(),
        json.dumps(world.traffic_mix, sort_keys=True),
        tuple(sorted((device, tuple(factors)) for device, factors in world.device_factors.items())),
        world.latency_factor("search"),
        world.delivery_threshold,
        world.delivery_fee_amount,
        world.payment_failure_probability(),
        tuple(sorted(code.items(), key=lambda item: item[0])),
        world.promo_code_expired(),
    )


def next_hour(moment: datetime) -> datetime:
    return moment.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)


class Labels:
    """Minute and hour keys by offset from an origin, made once each (formatting a time is the slow part of counting)."""

    def __init__(self, origin: datetime):
        self.origin, self._minutes, self._hours = origin, {}, {}

    def minute(self, index: int) -> str:
        if index not in self._minutes:
            self._minutes[index] = minute_key(self.origin + timedelta(minutes=index))
        return self._minutes[index]

    def hour(self, index: int) -> str:
        if index not in self._hours:
            self._hours[index] = hour_key(self.origin.replace(minute=0) + timedelta(hours=index))
        return self._hours[index]

    def hour_index(self, seconds: np.ndarray) -> np.ndarray:
        """The clock hour of each time (seconds since the origin), counted from the hour that holds the origin."""
        return np.floor((seconds + self.origin.minute * 60.0) / 3600).astype(np.int64)


class Backfill:
    def __init__(self, spec: Spec, catalog: Catalog, baseline: bh.Baseline, tracked: Collection[int], volume_scale: float = 1.0):
        self.spec, self.catalog, self.baseline, self.volume_scale = spec, catalog, baseline, volume_scale
        shop, mix = spec.shop, spec.shop.mix
        self.behaviour = spec.behaviour
        self.query_types, self.categories, self.devices = list(mix.query), list(mix.category), list(mix.device)
        self.cells = shop.cells()
        self.click_base = np.array([baseline.click_base[c] for c in self.cells])
        self.cart_base = np.array([baseline.cart_base[c] for c in self.cells])
        self.cart_mean = np.array([baseline.cart_mult_mean[c[0], c[1]] for c in self.cells])
        self.weights = bh.position_weights(self.behaviour)
        self.window = shop.time.session_window_minutes * 60.0
        self.timeout_ms = shop.latency.timeout_ms
        self.category_of_query = np.array([self.categories.index(c) for c in catalog.query_category])
        self.groups = self._query_groups()
        self.tracked_ids = [int(p) for p in tracked]
        self.tracked_rows = np.array([catalog.product_row[p] for p in self.tracked_ids], dtype=np.int64)

    def _query_groups(self) -> list[tuple[np.ndarray, np.ndarray]]:
        """For each (query type, category): its queries and the running total of their volume (the order of the cell index)."""
        groups = []
        for kind in self.query_types:
            for category in self.categories:
                rows = np.array(
                    [
                        i
                        for i, (t, c) in enumerate(zip(self.catalog.query_type, self.catalog.query_category, strict=True))
                        if t == kind and c == category
                    ]
                )
                volume = self.catalog.query_volume[rows]
                groups.append((rows, np.cumsum(volume / volume.sum())))
        return groups

    # ---- the timeline --------------------------------------------------------------------------------------------------------
    def run(
        self, segments: list[Segment], seed: int, sink: Aggregates, on_chunk: Callable[[datetime], None] | None = None
    ) -> list[tuple[str, dict]]:
        """Simulate every segment in pieces of at most one clock hour, adding to `sink`. After each piece `on_chunk(its end)` is
        called, so a caller can write what is complete and forget it. Returns the hourly snapshots: (hour, statistics)."""
        for segment in segments:
            cursor = segment.start
            while cursor < segment.end:
                stop = min(segment.end, next_hour(cursor))
                self._chunk(segment, cursor, stop, np.random.default_rng([seed, int(cursor.timestamp())]), sink)
                if on_chunk:
                    on_chunk(stop)
                cursor = stop
        return self._snapshots(segments)

    @staticmethod
    def _snapshots(segments: list[Segment]) -> list[tuple[str, dict]]:
        """The hour that holds a segment's start is snapshotted with the shop as it was when the hour began (the first segment
        covers the hour the whole run starts in); every later hour start inside a segment takes that segment's numbers."""
        found = {}
        first = segments[0].start.replace(minute=0, second=0, microsecond=0)
        found[hour_key(first)] = segments[0].stats
        for segment in segments:
            hour = next_hour(segment.start) if segment.start.minute or segment.start.second else segment.start
            while hour < segment.end:
                found[hour_key(hour)] = segment.stats
                hour += timedelta(hours=1)
        return sorted(found.items())

    # ---- one piece -----------------------------------------------------------------------------------------------------------
    def _chunk(self, seg: Segment, start: datetime, stop: datetime, rng: np.random.Generator, sink: Aggregates) -> None:
        spec, b = self.spec, self.behaviour
        shop, base, tables = spec.shop, self.baseline, seg.tables
        origin = start.replace(second=0, microsecond=0)
        labels = Labels(origin)
        hod0 = bh.hour_of_day(origin)
        offset0, span = (start - origin).total_seconds(), (stop - start).total_seconds()

        # arrivals: a Poisson count for each minute (or part of one), at the rhythm of that minute
        minutes = np.arange(int(np.ceil((offset0 + span) / 60)))
        lo, hi = np.maximum(offset0, minutes * 60.0), np.minimum(offset0 + span, (minutes + 1) * 60.0)
        rate = shop.scale.sessions_per_hour / 3600 * shop.rhythm.traffic_multiplier(hod0 + (lo + hi) / 7200) * self.volume_scale
        per_minute = rng.poisson(rate * (hi - lo))
        sessions = int(per_minute.sum())
        if not sessions:
            return
        started = np.repeat(lo, per_minute) + rng.random(sessions) * np.repeat(hi - lo, per_minute)

        # who they are
        shares = lambda dimension, names: np.array([seg.mix[dimension][n] for n in names])  # noqa: E731
        qi = rng.choice(len(self.query_types), sessions, p=shares("query", self.query_types))
        ci = rng.choice(len(self.categories), sessions, p=shares("category", self.categories))
        di = rng.choice(len(self.devices), sessions, p=shares("device", self.devices))
        cell = (qi * len(self.categories) + ci) * len(self.devices) + di
        click_factor = np.array([seg.device_factors[d][0] for d in self.devices])[di]
        cart_factor = np.array([seg.device_factors[d][1] for d in self.devices])[di]

        # their searches
        searches = bh.draw_search_counts(rng, sessions, b)
        total = int(searches.sum())
        sess = np.repeat(np.arange(sessions), searches)
        first = np.cumsum(searches) - searches
        index_in_session = np.arange(total) - first[sess]
        group = (qi * len(self.categories) + ci)[sess]
        query_row, draw = np.empty(total, dtype=np.int64), rng.random(total)
        for number, (rows, cumulative) in enumerate(self.groups):
            mine = group == number
            if mine.any():
                query_row[mine] = rows[np.minimum(np.searchsorted(cumulative, draw[mine]), len(rows) - 1)]
        latency = shop.latency.sample(total, slowdown=seg.latency_factor, rng=rng)
        timed_out = latency >= self.timeout_ms

        # clicks: the chance falls with worse results and slower answers
        relevance = bh.relevance_factor(tables.quality[query_row], base.state.quality[query_row], b)
        patience = bh.patience(latency, b, self.timeout_ms)
        chance = bh.click_chance(self.click_base[cell][sess], relevance, patience, base.patience_mean) * click_factor[sess]
        clicked = ~timed_out & (rng.random(total) < chance)
        position = rng.choice(len(self.weights), total, p=self.weights)

        # when each step happens: a search after a click comes later by the click and cart waits too
        wait = lambda median: bh.think_seconds(rng, median, b, total)  # noqa: E731
        to_click, to_cart, between = (
            wait(b.think_search_to_click_s),
            wait(b.think_click_to_cart_s),
            wait(b.think_between_searches_s),
        )
        after_click = np.concatenate([[0.0], (clicked * (to_click + to_cart))[:-1]])
        gap = np.where(index_in_session >= 1, between + after_click, 0.0)
        running = np.cumsum(gap)
        elapsed = running - running[first][sess]  # seconds since the session's first search
        searched = elapsed <= self.window
        click_ok = clicked & searched & (elapsed + to_click <= self.window)
        cart_stage = click_ok & (elapsed + to_click + to_cart <= self.window)
        t_search = started[sess] + elapsed
        t_click = t_search + to_click
        t_cart = t_click + to_cart

        # carts: by the clicked item's availability and price
        item = tables.rows[query_row, position]
        price = tables.price[query_row, position]
        item_factor = tables.available[query_row, position] * bh.price_factor(price / self.catalog.base_price[item], b)
        kpi = shop.rhythm.kpi_multiplier(hod0 + t_cart / 3600)
        cart_chance = bh.cart_chance(self.cart_base[cell][sess], item_factor, kpi, self.cart_mean[cell][sess]) * cart_factor[sess]
        carted = cart_stage & (rng.random(total) < cart_chance)

        # checkout, for the first cart of each session
        cart_at = np.flatnonzero(carted)
        _, which = np.unique(sess[cart_at], return_index=True)
        first_cart = cart_at[which]
        count = len(first_cart)
        value = price[first_cart]
        fee = np.where(value >= seg.delivery_threshold, 0.0, seg.delivery_fee)
        start_chance = bh.checkout_start_chance(base.checkout_start_base, fee, value, base.sensitivity, base.checkout_normaliser)
        t_checkout = t_cart[first_cart] + bh.think_seconds(rng, b.think_cart_to_checkout_s, b, count)
        checkout = rng.random(count) < start_chance
        promo_error = checkout & (rng.random(count) < seg.promo_order_share) & seg.promo_ended
        leave = promo_error & (rng.random(count) < seg.promo_leave_share)
        abandon = checkout & ~leave & (rng.random(count) < bh.abandonment_probability(spec))
        pay = checkout & ~leave & ~abandon
        t_pay = t_checkout + bh.think_seconds(rng, b.think_checkout_to_payment_s, b, count)
        failed = pay & (rng.random(count) < seg.payment_failure)
        ordered = pay & ~failed

        # counting: sessions under the minute and cell they began in, events under the minute they happened in
        has_click = np.bincount(sess[click_ok], minlength=sessions) > 0
        has_cart = np.bincount(sess[carted], minlength=sessions) > 0
        count_in = lambda field, seconds, cells: self._count(sink, labels, field, seconds, cells)  # noqa: E731
        cell_of_search = cell[sess]
        count_in("sess_started", started, cell)
        count_in("sess_click", started[has_click], cell[has_click])
        count_in("sess_atc", started[has_cart], cell[has_cart])
        count_in("ev_searches", t_search[searched], cell_of_search[searched])
        count_in("ev_timeouts", t_search[searched & timed_out], cell_of_search[searched & timed_out])
        count_in("ev_clicks", t_click[click_ok], cell_of_search[click_ok])
        count_in("ev_carts", t_cart[carted], cell_of_search[carted])
        first_cell = cell_of_search[first_cart]
        count_in("ev_checkout_starts", t_checkout[checkout], first_cell[checkout])
        count_in("ev_promo_code_errors", t_checkout[promo_error], first_cell[promo_error])
        count_in("ev_orders", t_pay[ordered], first_cell[ordered])
        count_in("ev_payment_failures", t_pay[failed], first_cell[failed])
        self._latency(sink, labels, t_search[searched], self.category_of_query[query_row][searched], latency[searched])
        self._items(
            sink, labels, tables, query_row, t_search, searched & ~timed_out, (t_click, item, click_ok), (t_cart, item, carted)
        )

    # ---- counting ------------------------------------------------------------------------------------------------------------
    def _count(self, sink: Aggregates, labels: Labels, field: str, seconds: np.ndarray, cells: np.ndarray) -> None:
        if not len(seconds):
            return
        key = np.floor(seconds / 60).astype(np.int64) * len(self.cells) + cells
        unique, counts = np.unique(key, return_counts=True)
        sink.add_many(
            field, [(labels.minute(int(k // len(self.cells))), self.cells[int(k % len(self.cells))]) for k in unique], counts
        )

    def _latency(self, sink: Aggregates, labels: Labels, seconds: np.ndarray, category: np.ndarray, latency: np.ndarray) -> None:
        if not len(seconds):
            return
        bins = latency_bin(latency, self.timeout_ms).astype(np.int64)
        key = (np.floor(seconds / 60).astype(np.int64) * len(self.categories) + category) * BINS + bins
        unique, counts = np.unique(key, return_counts=True)
        for k, n in zip(unique, counts, strict=True):
            minute, rest = divmod(int(k), len(self.categories) * BINS)
            sink.add_latency(labels.minute(minute), self.categories[rest // BINS], rest % BINS, int(n))

    def _items(self, sink, labels, tables, query_row, t_search, shown, clicks, carts) -> None:
        """Impressions of the ten results of every answered search, and clicks and carts, by item and clock hour.
        `clicks` and `carts` are (time, item row, which happened)."""
        rows, unavailable = tables.rows[query_row[shown]], ~tables.available[query_row[shown]]
        hours = np.repeat(labels.hour_index(t_search[shown]), rows.shape[1])
        self._write_items(sink, labels, "impressions", hours, rows.ravel(), None)
        self._write_items(sink, labels, "unavailable_impressions", hours, rows.ravel(), unavailable.ravel())
        for field, (seconds, item, happened) in (("clicks", clicks), ("carts", carts)):
            self._write_items(sink, labels, field, labels.hour_index(seconds[happened]), item[happened], None)

    def _write_items(self, sink, labels, field, hours, product_rows, only) -> None:
        if only is not None:
            hours, product_rows = hours[only], product_rows[only]
        for hour in np.unique(hours):
            per_product = np.bincount(product_rows[hours == hour], minlength=self.catalog.n_products)
            tracked = per_product[self.tracked_rows]
            label = labels.hour(int(hour))
            for product_id, n in zip(self.tracked_ids, tracked, strict=True):
                if n:
                    sink.add_item(label, product_id, field, int(n))
            other = int(per_product.sum() - tracked.sum())
            if other:
                sink.add_item(label, OTHER_ITEMS, field, other)
