"""The shop's shopper routes (plan step 3): search, click, cart, checkout, promo, pay, and what each one records."""

from datetime import timedelta
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from rca.core.clock import RealClock
from rca.core.spec import load_spec
from rca.shop import shopper_api
from rca.shop.events import EventSink
from rca.shop.recorder import Recorder
from rca.shop.shopping import Shopping
from rca.shop.world import PROMO_CODE, World

SESSION = {"session_id": "s1"}


@pytest.fixture
async def api(tmp_path, small_catalog_path):
    """The shopper routes on a small shop with a real clock, where a search takes about a millisecond instead of 150."""
    world = World(tmp_path / "data", load_spec(), RealClock(), small_catalog_path)
    world.latency_degrade("search", 0.01)
    recorder = Recorder(world, tracked=[])
    shopping = Shopping(world, EventSink(world.clock, 5), recorder)
    app = FastAPI()
    app.include_router(shopper_api.router)
    app.state.storefront = SimpleNamespace(shopping=shopping)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://shop") as client:
        yield SimpleNamespace(client=client, world=world, shopping=shopping, recorder=recorder)
    world.close()


def total(api, field):
    return sum(counts[field] for counts in api.recorder.aggregates.minutes.values())


async def search(api, session="s1", index=0, device="web"):
    query_id = int(api.world.catalog.query_ids[index])
    reply = await api.client.post("/shop/search", json={"session_id": session, "query_id": query_id, "device": device})
    return reply, query_id


async def a_search_and_its_first_hit(api, session="s1"):
    reply, query_id = await search(api, session)
    return reply.json()["hits"][0], query_id


async def test_a_search_answers_with_ten_results_a_quality_and_a_measured_time(api):
    reply, query_id = await search(api)
    body = reply.json()
    assert reply.status_code == 200 and body["query_id"] == query_id and len(body["hits"]) == 10
    assert [hit["position"] for hit in body["hits"]] == list(range(1, 11))
    assert set(body["hits"][0]) == {"product_id", "title", "price", "on_promotion", "available", "position"}
    assert 0 <= body["quality"] <= 1 and body["elapsed_ms"] > 0
    assert total(api, "sess_started") == 1 and total(api, "ev_searches") == 1


async def test_a_search_for_an_unknown_query_or_a_bad_device_is_refused(api):
    reply = await api.client.post("/shop/search", json={**SESSION, "query_id": 10**9, "device": "web"})
    assert reply.status_code == 404
    reply = await api.client.post("/shop/search", json={**SESSION, "query_id": 1, "device": "toaster"})
    assert reply.status_code == 422
    assert total(api, "ev_searches") == 0


async def test_a_click_is_recorded_and_an_unknown_product_is_refused(api):
    hit, query_id = await a_search_and_its_first_hit(api)
    body = {**SESSION, "query_id": query_id, "product_id": hit["product_id"], "position": 1, "device": "web"}
    assert (await api.client.post("/shop/click", json=body)).status_code == 200
    assert total(api, "ev_clicks") == 1 and total(api, "sess_click") == 1
    assert (await api.client.post("/shop/click", json={**body, "product_id": 10**9})).status_code == 404


async def test_adding_an_available_item_puts_it_in_the_cart_and_shows_the_delivery_fee(api):
    hit, query_id = await a_search_and_its_first_hit(api)
    reply = await api.client.post(
        "/shop/cart", json={**SESSION, "product_id": hit["product_id"], "query_id": query_id, "device": "web"}
    )
    cart = reply.json()["cart"]
    assert reply.status_code == 200 and cart["items"] == 1 and cart["value"] == pytest.approx(hit["price"])
    assert cart["delivery_fee"] == api.world.delivery_fee(cart["value"])
    assert total(api, "ev_carts") == 1 and total(api, "sess_atc") == 1


async def test_an_item_that_is_out_of_stock_cannot_be_added(api):
    hit, _ = await a_search_and_its_first_hit(api)
    api.world.unavailable[api.world.catalog.product_row[hit["product_id"]]] = True
    reply = await api.client.post("/shop/cart", json={**SESSION, "product_id": hit["product_id"], "device": "web"})
    assert reply.status_code == 409 and reply.json()["error"] == "Out of stock"
    assert total(api, "ev_carts") == 0 and api.shopping.carts == {}


async def test_checkout_needs_a_cart_then_counts_the_start_and_shows_the_total(api):
    assert (await api.client.post("/shop/checkout", json=SESSION)).status_code == 409
    hit, _ = await a_search_and_its_first_hit(api)
    await api.client.post("/shop/cart", json={**SESSION, "product_id": hit["product_id"], "device": "web"})
    reply = await api.client.post("/shop/checkout", json=SESSION)
    body = reply.json()
    assert reply.status_code == 200 and body["total"] == pytest.approx(body["value"] + body["delivery_fee"])
    assert total(api, "ev_checkout_starts") == 1


async def test_a_valid_promo_code_is_accepted_and_an_ended_or_unknown_one_is_an_error_that_is_counted(api):
    await a_search_and_its_first_hit(api)
    assert (await api.client.post("/shop/promo", json={**SESSION, "code": PROMO_CODE})).status_code == 200
    assert total(api, "ev_promo_code_errors") == 0
    api.world.promo_code_set_end(PROMO_CODE, api.world.clock.now() - timedelta(days=1))
    assert (await api.client.post("/shop/promo", json={**SESSION, "code": PROMO_CODE})).status_code == 409
    assert (await api.client.post("/shop/promo", json={**SESSION, "code": "NOSUCHCODE"})).status_code == 409
    assert total(api, "ev_promo_code_errors") == 2


async def test_paying_places_an_order_and_empties_the_cart(api):
    hit, _ = await a_search_and_its_first_hit(api)
    await api.client.post("/shop/cart", json={**SESSION, "product_id": hit["product_id"], "device": "web"})
    api.world.payment_set_failure(api.world.active_route, 0.0)
    assert (await api.client.post("/shop/pay", json=SESSION)).json() == {"status": "paid"}
    assert total(api, "ev_orders") == 1 and total(api, "ev_payment_failures") == 0 and api.shopping.carts == {}


async def test_a_failing_payment_route_fails_the_payment_and_keeps_the_cart(api):
    hit, _ = await a_search_and_its_first_hit(api)
    await api.client.post("/shop/cart", json={**SESSION, "product_id": hit["product_id"], "device": "web"})
    api.world.payment_set_failure(api.world.active_route, 1.0)
    reply = await api.client.post("/shop/pay", json=SESSION)
    assert reply.status_code == 402 and total(api, "ev_payment_failures") == 1 and total(api, "ev_orders") == 0
    assert api.shopping.carts["s1"]  # the shopper could try again


async def test_paying_with_nothing_in_the_cart_is_refused(api):
    assert (await api.client.post("/shop/pay", json=SESSION)).status_code == 409


async def test_a_search_slower_than_the_shopper_will_wait_times_out_and_is_counted(api):
    api.world.latency_degrade("search", 1000.0)
    api.shopping.timeout_seconds = 0.05
    reply, _ = await search(api)
    assert reply.status_code == 504 and reply.json() == {"timeout": True}
    assert total(api, "ev_timeouts") == 1 and total(api, "sess_started") == 1  # the shopper did try, so the session began
    assert api.shopping.search_service.counters["timeouts"] == 1


async def test_without_a_catalog_every_route_says_so():
    app = FastAPI()
    app.include_router(shopper_api.router)
    app.state.storefront = None
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://shop") as client:
        reply = await client.post("/shop/search", json={**SESSION, "query_id": 1, "device": "web"})
    assert reply.status_code == 503 and "rca build-catalog" in reply.json()["detail"]["error"]


async def test_a_session_id_is_required_and_bounded(api):
    for bad in ("", "x" * 65):
        reply = await api.client.post("/shop/checkout", json={"session_id": bad})
        assert reply.status_code == 422
