"""The search service of the shop (plan step 2): ranked results with prices, promotions, availability, a real response time."""

import asyncio
import logging
from collections import Counter
from dataclasses import dataclass

from rca.core.clock import Clock
from rca.core.ranking import rank
from rca.shop.world import World

log = logging.getLogger("rca.shop.search")
SEARCH_SERVICE = "search"
OUT_OF_STOCK = "Out of stock"


@dataclass(frozen=True)
class Hit:
    product_id: int
    title: str
    price: float
    on_promotion: bool
    available: bool
    position: int  # 1 is the top result


@dataclass(frozen=True)
class SearchResponse:
    query_id: int
    category: str
    hits: list[Hit]
    elapsed_ms: float  # measured in the handler on the clock, not computed: telemetry latency is a real measurement
    quality: float  # how relevant the top results are, 0 to 1: what a shopper sees at a glance


class SearchService:
    def __init__(self, world: World, clock: Clock | None = None):
        self.world, self.clock = world, clock or world.clock
        self.counters: Counter[str] = Counter()
        self._rng = world.rng("search-latency")

    async def search(self, query_id: int, device: str, category_hint: str | None, session_id: str) -> SearchResponse:
        """Up to 10 results from the current ranker, availability and prices.

        The simulated response time is the latency model's draw times the search service's current latency factor, and the handler
        waits that long. If the caller gives up first (the shopper simulator cancels after 2,000 ms) the service notes a
        timeout in its counters and an error-log sample."""
        world, started = self.world, self.clock.now()
        self.counters["requests"] += 1
        category = world.catalog.query_category[world.catalog.query_row[query_id]]
        results = rank(world.catalog, query_id, world.settings_for(category), world.unavailable)
        delay_ms = float(world.spec.shop.latency.sample(1, slowdown=world.latency_factor(SEARCH_SERVICE), rng=self._rng)[0])
        try:
            await self.clock.sleep(delay_ms / 1000)
        except asyncio.CancelledError:
            self.counters["timeouts"] += 1
            log.warning("search timed out: query=%s device=%s session=%s hint=%s", query_id, device, session_id, category_hint)
            raise
        hits = [self._hit(row, position) for position, row in enumerate(results.products, start=1)]
        elapsed_ms = (self.clock.now() - started).total_seconds() * 1000
        return SearchResponse(query_id, category, hits, elapsed_ms, results.quality())

    def _hit(self, row: int, position: int) -> Hit:
        world = self.world
        return Hit(
            product_id=int(world.catalog.product_ids[row]),
            title=world.catalog.product_title[row],
            price=world.price(row),
            on_promotion=bool(world.promo_discount[row] > 0),
            available=not bool(world.unavailable[row]),
            position=position,
        )


def add_to_cart(world: World, product_id: int) -> tuple[bool, str]:
    """A shopper cannot add an unavailable item to the cart: the storefront shows it as "Out of stock"."""
    row = world.catalog.product_row.get(product_id)
    if row is None:
        return False, "Unknown product"
    if world.unavailable[row]:
        return False, OUT_OF_STOCK
    return True, "Added to cart"
