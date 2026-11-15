"""The live simulator (plan step 3): a crowd of pretend shoppers, a busy client of the shop.

It runs inside the world process on the same event loop as the shop. Shoppers arrive as a Poisson process whose rate follows the
daily rhythm. Each shopper is an asynchronous task that talks to the shop over HTTP (a local address in a real run, an in-process
transport in tests), exactly as the storefront does, so the shop records the telemetry where a real shop would. The simulator only
decides what a shopper wants; every probability and every wait comes from `rca.simulator.behaviour` and the specification.

It reads the shoppers' own state from the world once per shopper: the traffic mix (a campaign changes it), the device factors (a
broken app changes them) and the promo code's use and leave shares. Everything the shop does comes back over HTTP.
"""

import asyncio
import logging
from datetime import datetime

import httpx
import numpy as np

from rca.core.clock import Clock
from rca.shop.world import World
from rca.simulator import behaviour as bh

log = logging.getLogger("rca.simulator.live")
PAUSE_POLL_SECONDS = 0.5


def hour_of_day(moment: datetime) -> float:
    return moment.hour + moment.minute / 60 + moment.second / 3600


class LiveSimulator:
    def __init__(
        self,
        world: World,
        baseline: bh.Baseline,
        client: httpx.AsyncClient,
        clock: Clock | None = None,
        rng: np.random.Generator | None = None,
        rate_scale: float = 1.0,
    ):
        self.world, self.baseline, self.client = world, baseline, client
        self.clock = clock or world.clock
        self.rng = rng or world.rng("shoppers")
        self.rate_scale = rate_scale  # tests run a fraction of the crowd
        self.spec, self.catalog = world.spec, world.catalog
        self.behaviour = self.spec.shop.behaviour
        self.timeout_ms = self.spec.shop.latency.timeout_ms
        self.window_seconds = self.spec.shop.time.session_window_minutes * 60
        self.weights = bh.position_weights(self.behaviour)
        self.paused, self.started = False, 0
        self._tasks: set[asyncio.Task] = set()
        self._groups = self._query_groups()

    # ---- the crowd -----------------------------------------------------------------------------------------------------------
    async def run(self) -> None:
        """Start shoppers for as long as this runs (cancel it to stop). New shoppers wait while paused; those under way finish."""
        per_second = self.spec.shop.scale.sessions_per_hour / 3600 * self.rate_scale
        while True:
            if self.paused:
                await self.clock.sleep(PAUSE_POLL_SECONDS)
                continue
            rate = per_second * self.spec.shop.rhythm.traffic_multiplier(hour_of_day(self.clock.now()))
            await self.clock.sleep(float(self.rng.exponential(1 / rate)))
            if not self.paused:
                self._start(self.shopper(f"sim-{self.started}"))
                self.started += 1

    def _start(self, work) -> None:
        task = asyncio.ensure_future(work)
        self._tasks.add(task)
        task.add_done_callback(self._finished)

    def _finished(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        if task.cancelled() or task.exception() is None:
            return
        problem = task.exception()
        if isinstance(problem, httpx.TransportError):  # the shop closed on us, as it does when it is stopped: not a bug
            log.warning("a simulated shopper lost contact with the shop: %s", problem)
        else:
            log.error("a simulated shopper failed", exc_info=problem)  # one broken shopper must not stop the crowd

    async def stop(self) -> None:
        """Cancel every shopper under way and wait until they are gone."""
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    @property
    def active(self) -> int:
        return len(self._tasks)

    # ---- one shopper ---------------------------------------------------------------------------------------------------------
    async def shopper(self, session_id: str) -> None:
        mix = self.world.traffic_mix or self.spec.shop.mix.dimensions()
        cell = (self._draw(mix["query"]), self._draw(mix["category"]), self._draw(mix["device"]))
        query_type, category, device = cell
        click_factor, cart_factor = self.world.device_factors[device]
        started, carted = self.clock.now(), False
        for index in range(int(bh.draw_search_counts(self.rng, 1, self.behaviour)[0])):
            if index:
                await self._think(self.behaviour.think_between_searches_s)
            if self._late(started):
                return
            row = self._draw_query(query_type, category)
            found = await self._search(session_id, int(self.catalog.query_ids[row]), device)
            if found is None:  # nothing came back in time: a shopper does not click on that
                continue
            relevance = bh.relevance_factor(found["quality"], self.baseline.state.quality[row], self.behaviour)
            patience = bh.patience(found["elapsed_ms"], self.behaviour, self.timeout_ms)
            if self.rng.random() >= self.baseline.click_chance(cell, relevance, patience) * click_factor:
                continue
            added = await self._click_and_maybe_add(session_id, cell, found, started, cart_factor)
            if added is None:
                return  # the session ran past the window: what comes after is not counted
            if added and not carted:
                carted = True
                self._start(self._checkout(session_id, added))

    async def _click_and_maybe_add(self, session_id, cell, found, started, cart_factor):
        """Click one of the results; maybe add it. Returns the cart after adding, False if nothing was added, None if too late."""
        position = int(self.rng.choice(len(self.weights), p=self.weights))
        hit = found["hits"][position]
        await self._think(self.behaviour.think_search_to_click_s)
        if self._late(started):
            return None
        await self.client.post(
            "/shop/click",
            json={
                "session_id": session_id,
                "query_id": found["query_id"],
                "product_id": hit["product_id"],
                "position": position + 1,
                "device": cell[2],
            },
        )
        await self._think(self.behaviour.think_click_to_cart_s)
        if self._late(started):
            return None
        base_price = self.catalog.base_price[self.catalog.product_row[hit["product_id"]]]
        wanted = float(hit["available"]) * bh.price_factor(hit["price"] / base_price, self.behaviour)
        kpi = self.spec.shop.rhythm.kpi_multiplier(hour_of_day(self.clock.now()))
        if self.rng.random() >= self.baseline.cart_chance(cell, wanted, kpi) * cart_factor:
            return False
        reply = await self.client.post(
            "/shop/cart",
            json={
                "session_id": session_id,
                "product_id": hit["product_id"],
                "query_id": found["query_id"],
                "position": position + 1,
                "device": cell[2],
            },
        )
        return reply.json()["cart"] if reply.status_code == 200 else False

    async def _checkout(self, session_id: str, cart: dict) -> None:
        """What follows a cart: maybe start checkout (less likely when delivery costs a lot against the cart), maybe a promo code,
        maybe walk away, then pay. These waits are not cut off by the session window."""
        b = self.behaviour
        chance = bh.checkout_start_chance(
            self.baseline.checkout_start_base,
            cart["delivery_fee"],
            cart["value"],
            self.baseline.sensitivity,
            self.baseline.checkout_normaliser,
        )
        await self._think(b.think_cart_to_checkout_s)
        if self.rng.random() >= chance:
            return
        await self.client.post("/shop/checkout", json={"session_id": session_id})
        promo = self.world.promo_code()
        if self.rng.random() < promo["order_share"]:
            reply = await self.client.post("/shop/promo", json={"session_id": session_id, "code": promo["code"]})
            if reply.status_code != 200 and self.rng.random() < promo["leave_share"]:
                return  # the code failed and the shopper leaves
        if self.rng.random() < bh.abandonment_probability(self.spec):
            return
        await self._think(b.think_checkout_to_payment_s)
        await self.client.post("/shop/pay", json={"session_id": session_id})

    # ---- small helpers -------------------------------------------------------------------------------------------------------
    async def _search(self, session_id: str, query_id: int, device: str) -> dict | None:
        try:
            reply = await self.client.post(
                "/shop/search", json={"session_id": session_id, "query_id": query_id, "device": device}
            )
        except httpx.TimeoutException:
            return None
        return reply.json() if reply.status_code == 200 else None

    async def _think(self, median_seconds: float) -> None:
        await self.clock.sleep(bh.think_seconds(self.rng, median_seconds, self.behaviour))

    def _late(self, started: datetime) -> bool:
        return (self.clock.now() - started).total_seconds() > self.window_seconds

    def _draw(self, shares: dict[str, float]) -> str:
        names = list(shares)
        return names[int(self.rng.choice(len(names), p=np.array(list(shares.values())) / sum(shares.values())))]

    def _draw_query(self, query_type: str, category: str) -> int:
        rows, cumulative = self._groups[query_type, category]
        return int(rows[min(int(np.searchsorted(cumulative, self.rng.random())), len(rows) - 1)])

    def _query_groups(self) -> dict[tuple[str, str], tuple[np.ndarray, np.ndarray]]:
        """For each (query type, category): its queries (rows) and the running total of their search volume, to draw from."""
        groups = {}
        for kind in self.spec.shop.mix.query:
            for category in self.spec.shop.mix.category:
                rows = np.array(
                    [
                        i
                        for i, (t, c) in enumerate(zip(self.catalog.query_type, self.catalog.query_category, strict=True))
                        if t == kind and c == category
                    ]
                )
                volume = self.catalog.query_volume[rows]
                groups[kind, category] = (rows, np.cumsum(volume / volume.sum()))
        return groups
