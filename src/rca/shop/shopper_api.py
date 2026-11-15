"""The shop's routes for shoppers that are not a person at a browser (plan step 3): search, click, cart, checkout, promo, pay.

The simulated shoppers call these over local HTTP, exactly as the storefront page's own script would, and the shop records what
happens here, where a real shop would. Every route does its work through `Shopping`, the same operations the storefront uses.
"""

from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from rca.core.constants import DEVICES
from rca.shop.shopping import SIMULATED, NothingToBuy, PromoCodeError, Shopping

router = APIRouter(prefix="/shop")
Device = Literal[*DEVICES]


class Shopper(BaseModel):
    session_id: str = Field(min_length=1, max_length=64)


class SearchIn(Shopper):
    query_id: int
    device: Device


class ClickIn(Shopper):
    query_id: int
    product_id: int
    position: int = Field(ge=1, le=10)
    device: Device


class CartIn(Shopper):
    product_id: int
    query_id: int | None = None
    position: int | None = Field(default=None, ge=1, le=10)
    device: Device


class PromoIn(Shopper):
    code: str = Field(min_length=1, max_length=40)


def _shopping(request: Request) -> Shopping:
    front = getattr(request.app.state, "storefront", None)
    if front is None:
        raise HTTPException(503, {"error": "the shop is not running: there is no catalog (run `rca build-catalog`)"})
    return front.shopping


def _known_product(shopping: Shopping, product_id: int) -> None:
    if product_id not in shopping.world.catalog.product_row:
        raise HTTPException(404, {"error": "unknown product"})


@router.post("/search")
async def search(request: Request, body: SearchIn):
    shopping = _shopping(request)
    if body.query_id not in shopping.world.catalog.query_row:
        raise HTTPException(404, {"error": "unknown query"})
    try:
        response = await shopping.search(body.session_id, body.query_id, body.device, SIMULATED)
    except TimeoutError:
        return JSONResponse({"timeout": True}, status_code=504)
    return {
        "query_id": response.query_id,
        "category": response.category,
        "elapsed_ms": response.elapsed_ms,
        "quality": response.quality,
        "hits": [vars(hit) for hit in response.hits],
    }


@router.post("/click")
async def click(request: Request, body: ClickIn):
    shopping = _shopping(request)
    _known_product(shopping, body.product_id)
    shopping.click(body.session_id, body.query_id, body.product_id, body.position, body.device, SIMULATED)
    return {"status": "recorded"}


@router.post("/cart")
async def cart(request: Request, body: CartIn):
    shopping = _shopping(request)
    _known_product(shopping, body.product_id)
    allowed, message = shopping.add_to_cart(
        body.session_id, body.query_id, body.product_id, body.position, body.device, SIMULATED
    )
    if not allowed:
        return JSONResponse({"error": message}, status_code=409)
    return {"status": "added", "cart": shopping.cart(body.session_id)}


@router.post("/checkout")
async def checkout(request: Request, body: Shopper):
    try:
        started = _shopping(request).checkout(body.session_id)
    except NothingToBuy:
        return JSONResponse({"error": "the cart is empty"}, status_code=409)
    return {"value": started.value, "delivery_fee": started.delivery_fee, "total": started.total}


@router.post("/promo")
async def promo(request: Request, body: PromoIn):
    try:
        _shopping(request).apply_promo_code(body.session_id, body.code)
    except PromoCodeError:
        return JSONResponse({"error": "this promo code is not valid"}, status_code=409)
    return {"status": "applied"}


@router.post("/pay")
async def pay(request: Request, body: Shopper):
    try:
        paid = _shopping(request).pay(body.session_id)
    except NothingToBuy:
        return JSONResponse({"error": "the cart is empty"}, status_code=409)
    if not paid:
        return JSONResponse({"error": "the payment failed"}, status_code=402)
    return {"status": "paid"}
