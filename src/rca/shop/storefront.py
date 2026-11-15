"""The storefront (/store): a very small page to search, look at a product and add it to the cart (plan step 2).

Every click on a result and every "Add to cart" goes to `POST /shop/event` with the session id from a cookie and the tag
`source=demo-user`. A search is recorded by the server when it renders the results. The page also polls `GET /shop/funnel/live`.
Nothing here loads anything from outside the machine, and every title is shown as text (templates escape it).
"""

import asyncio
import secrets
from dataclasses import dataclass
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from rca.core.constants import DEVICES
from rca.core.web import make_templates
from rca.shop.events import ADD_TO_CART, ADD_TO_CART_BLOCKED, CLICK, DEMO_USER, SEARCH, EventSink
from rca.shop.search import SearchService, add_to_cart
from rca.shop.world import World

SESSION_COOKIE = "rca_session"
DEVICE = DEVICES[0]  # the page is the web storefront
SUGGESTIONS = 8
templates = make_templates(Path(__file__).parent / "templates")
router = APIRouter()


class Storefront:
    """What the routes share: the shop, the event sink, the carts (in memory) and an index for matching what a person types."""

    def __init__(self, world: World, events: EventSink):
        self.world, self.events, self.search = world, events, SearchService(world)
        self.carts: dict[str, list[int]] = {}
        self.timeout_seconds = world.spec.shop.latency.timeout_ms / 1000  # a search slower than this is given up on
        catalog = world.catalog
        self._exact = {text.lower(): query_id for query_id, text in zip(catalog.query_ids, catalog.query_text, strict=True)}
        self._tokens = [set(text.lower().split()) for text in catalog.query_text]

    def find_query(self, typed: str) -> int | None:
        """The catalog query that best matches what was typed: an exact match, else the most words in common (ties: the first)."""
        typed = " ".join(typed.lower().split())
        if typed in self._exact:
            return int(self._exact[typed])
        words = set(typed.split())
        best, best_score = None, 0.0
        for row, tokens in enumerate(self._tokens):
            score = len(words & tokens) / len(words | tokens) if words else 0.0
            if score > best_score:
                best, best_score = row, score
        return int(self.world.catalog.query_ids[best]) if best is not None else None

    def suggestions(self) -> list[str]:
        catalog = self.world.catalog
        return [text for text, kind in zip(catalog.query_text, catalog.query_type, strict=True) if kind == "head"][:SUGGESTIONS]

    def product(self, product_id: int) -> dict | None:
        world, row = self.world, self.world.catalog.product_row.get(product_id)
        if row is None:
            return None
        category = world.catalog.product_category[row]
        return {
            "id": product_id,
            "title": world.catalog.product_title[row],
            "category": category,
            "price": world.price(row),
            "list_price": round(float(world.catalog.base_price[row]) * world.price_multiplier[category], 2),
            "on_promotion": bool(world.promo_discount[row] > 0),
            "available": not bool(world.unavailable[row]),
        }

    def cart(self, session_id: str) -> dict:
        prices = [self.world.price(self.world.catalog.product_row[p]) for p in self.carts.get(session_id, [])]
        value = round(sum(prices), 2)
        return {"items": len(prices), "value": value, "delivery_fee": self.world.delivery_fee(value) if prices else 0.0}


def _front(request: Request) -> Storefront:
    front = getattr(request.app.state, "storefront", None)
    if front is None:
        raise HTTPException(503, "The shop is not running: there is no catalog (run `rca build-catalog`).")
    return front


@dataclass(frozen=True)
class Visit:
    """Who is asking: the session id (from the cookie, or a new one) and whether the cookie still has to be set."""

    session_id: str
    is_new: bool


def _visit(request: Request) -> Visit:
    """Decided once per request: asking twice on a first visit would give two different new ids."""
    existing = request.cookies.get(SESSION_COOKIE)
    return Visit(existing, False) if existing else Visit(f"sess-{secrets.token_hex(8)}", True)


def _page(request: Request, visit: Visit, name: str, context: dict, status_code: int = 200):
    context = {"program": "world", "banner": None, **context}
    response = templates.TemplateResponse(request, name, context, status_code=status_code)
    if visit.is_new:
        response.set_cookie(SESSION_COOKIE, visit.session_id, httponly=True, samesite="lax")
    return response


@router.get("/store", response_class=HTMLResponse)
async def store(request: Request, q: str = ""):
    front, visit = _front(request), _visit(request)
    context = {"q": q, "hits": None, "message": None, "suggestions": front.suggestions(), "query_id": None}
    query = q.strip()
    if query:
        query_id = front.find_query(query)
        if query_id is None:
            context["message"] = f"Nothing matches “{query}”. Try one of the searches below."
        else:
            try:
                response = await asyncio.wait_for(
                    front.search.search(query_id, DEVICE, None, visit.session_id), front.timeout_seconds
                )
            except TimeoutError:
                context["message"] = "The search took too long. Please try again."
                return _page(request, visit, "store.html", context, status_code=504)
            front.events.record(visit.session_id, SEARCH, DEMO_USER, device=DEVICE, query_id=query_id)
            context.update(hits=response.hits, query_id=query_id)
    return _page(request, visit, "store.html", context)


@router.get("/store/product/{product_id}", response_class=HTMLResponse)
def product_page(request: Request, product_id: int, query_id: int | None = None, position: int | None = None):
    front, visit = _front(request), _visit(request)
    product = front.product(product_id)
    if product is None:
        return _page(
            request,
            visit,
            "store.html",
            {
                "q": "",
                "hits": None,
                "message": "That product does not exist.",
                "suggestions": front.suggestions(),
                "query_id": None,
            },
            404,
        )
    policy = {"threshold": front.world.delivery_threshold, "fee": front.world.delivery_fee_amount}
    return _page(
        request, visit, "product.html", {"product": product, "query_id": query_id, "position": position, "policy": policy}
    )


class EventIn(BaseModel):
    type: str = Field(pattern="^(click|add_to_cart)$")
    product_id: int
    query_id: int | None = None
    position: int | None = Field(default=None, ge=1, le=10)
    source: str = Field(default=DEMO_USER, pattern=f"^{DEMO_USER}$")


@router.post("/shop/event")
def shop_event(request: Request, body: EventIn):
    front = _front(request)
    session_id = request.cookies.get(SESSION_COOKIE)
    if not session_id:
        raise HTTPException(400, {"error": "no session: open the shop page first"})
    if body.product_id not in front.world.catalog.product_row:
        raise HTTPException(404, {"error": "unknown product"})
    fields = {"device": DEVICE, "query_id": body.query_id, "product_id": body.product_id, "position": body.position}
    if body.type == CLICK:
        front.events.record(session_id, CLICK, body.source, **fields)
        return {"status": "recorded"}
    allowed, message = add_to_cart(front.world, body.product_id)
    if not allowed:
        front.events.record(session_id, ADD_TO_CART_BLOCKED, body.source, **fields)
        return JSONResponse({"error": message}, status_code=409)
    front.carts.setdefault(session_id, []).append(body.product_id)
    front.events.record(session_id, ADD_TO_CART, body.source, **fields)
    return {"status": "added", "message": message, "cart": front.cart(session_id)}


@router.get("/shop/funnel/live")
def funnel_live(request: Request):
    return _front(request).events.funnel_live()
