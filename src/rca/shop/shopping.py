"""What the shop does when a shopper acts (plan step 3): one set of operations for the storefront and the simulated shoppers.

Every operation does the shop's real work (search, cart rules, promo code check, payment) and tells the telemetry recorder, so a
click on the demo storefront and a click by a simulated shopper take the same path and look the same in the funnel. Only events
tagged `demo-user` also go to the in-memory readout the storefront page shows: the crowd would drown the one visitor in it.
"""

import threading
from dataclasses import dataclass

from rca.core.clock import within
from rca.shop.events import ADD_TO_CART, ADD_TO_CART_BLOCKED, CLICK, DEMO_USER, SEARCH, EventSink
from rca.shop.recorder import Recorder
from rca.shop.search import SearchResponse, SearchService, add_to_cart
from rca.shop.world import World, WorldError

SIMULATED = "sim"


class PromoCodeError(Exception):
    """The code is unknown or has ended."""


class NothingToBuy(Exception):
    """Checkout or payment without anything in the cart."""


@dataclass(frozen=True)
class Checkout:
    value: float
    delivery_fee: float

    @property
    def total(self) -> float:
        return round(self.value + self.delivery_fee, 2)


class Shopping:
    def __init__(self, world: World, events: EventSink, recorder: Recorder):
        self.world, self.events, self.recorder = world, events, recorder
        self.search_service = SearchService(world)
        self.carts: dict[str, list[int]] = {}
        self.timeout_seconds = world.spec.shop.latency.timeout_ms / 1000  # a search slower than this is given up on
        self._payment_rng, self._lock = world.rng("payment"), threading.Lock()

    def _tell(self, session_id: str, kind: str, source: str, **fields) -> None:
        if source == DEMO_USER:
            self.events.record(session_id, kind, source, **fields)

    async def search(self, session_id: str, query_id: int, device: str, source: str = SIMULATED) -> SearchResponse:
        """Up to ten results. Raises TimeoutError (and records it) if the shop takes longer than the shopper will wait."""
        try:
            response = await within(
                self.world.clock, self.search_service.search(query_id, device, None, session_id), self.timeout_seconds
            )
        except TimeoutError:
            self.recorder.search(session_id, query_id, device, None)
            raise
        self.recorder.search(session_id, query_id, device, response)
        self._tell(session_id, SEARCH, source, device=device, query_id=query_id)
        return response

    def click(self, session_id: str, query_id: int | None, product_id: int, position: int | None, device: str, source: str):
        self.recorder.click(session_id, product_id)
        self._tell(session_id, CLICK, source, device=device, query_id=query_id, product_id=product_id, position=position)

    def add_to_cart(
        self, session_id: str, query_id: int | None, product_id: int, position: int | None, device: str, source: str
    ) -> tuple[bool, str]:
        """Add if the item is available. An item out of stock is refused (and shown to the shopper as such)."""
        allowed, message = add_to_cart(self.world, product_id)
        fields = {"device": device, "query_id": query_id, "product_id": product_id, "position": position}
        if not allowed:
            self._tell(session_id, ADD_TO_CART_BLOCKED, source, **fields)
            return False, message
        self.carts.setdefault(session_id, []).append(product_id)
        self.recorder.cart(session_id, product_id)
        self._tell(session_id, ADD_TO_CART, source, **fields)
        return True, message

    def cart(self, session_id: str) -> dict:
        prices = [self.world.price(self.world.catalog.product_row[p]) for p in self.carts.get(session_id, [])]
        value = round(sum(prices), 2)
        return {"items": len(prices), "value": value, "delivery_fee": self.world.delivery_fee(value) if prices else 0.0}

    def checkout(self, session_id: str) -> Checkout:
        """The shopper starts checkout: counted, and the delivery fee shown."""
        cart = self.cart(session_id)
        if not cart["items"]:
            raise NothingToBuy
        self.recorder.checkout_start(session_id)
        self.recorder.cart_fee(session_id, cart["delivery_fee"] > 0)
        return Checkout(cart["value"], cart["delivery_fee"])

    def apply_promo_code(self, session_id: str, code: str) -> None:
        """Raises PromoCodeError (and counts it) if the code is unknown or has ended."""
        try:
            expired = self.world.promo_code_expired(code)
        except WorldError:  # an unknown code
            self.recorder.promo_code_error(session_id, code, expired=False)
            raise PromoCodeError(code) from None
        if expired:
            self.recorder.promo_code_error(session_id, code, expired=True)
            raise PromoCodeError(code)

    def pay(self, session_id: str) -> bool:
        """Pay by the active route. It fails with the route's failure probability; the answer is counted either way."""
        if not self.carts.get(session_id):
            raise NothingToBuy
        with self._lock:
            route = self.world.active_route
            paid = self._payment_rng.random() >= self.world.payment_failure_probability()
        self.recorder.payment_attempt(session_id, route)
        if paid:
            self.recorder.order(session_id)
        else:
            self.recorder.payment_failure(session_id, route)
        if paid:
            self.carts.pop(session_id, None)  # the order is placed: the cart is empty again
        return paid

    def forget(self, session_ids: list[str]) -> None:
        for session_id in session_ids:
            self.carts.pop(session_id, None)
