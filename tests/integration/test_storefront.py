"""The storefront through the real world app: search, product page, add to cart, events, funnel (plan step 2)."""

import re

import pytest

from rca.shop.events import ADD_TO_CART, ADD_TO_CART_BLOCKED, CLICK, SEARCH


@pytest.fixture
def front(shop):
    return shop.app.state.storefront


def first_query(front, category=None):
    catalog = front.world.catalog
    for query_id, text, cat in zip(catalog.query_ids, catalog.query_text, catalog.query_category, strict=True):
        if category is None or cat == category:
            return int(query_id), text
    raise AssertionError("no such query")


def open_session(shop, text):
    response = shop.get("/store", params={"q": text})
    assert response.status_code == 200
    return response


def product_ids(html):
    return [int(m) for m in re.findall(r'href="/store/product/(\d+)', html)]


def test_the_empty_page_has_a_labelled_search_box_and_popular_searches(shop):
    html = shop.get("/store").text
    assert '<label for="q"' in html and 'role="search"' in html and "Popular searches" in html
    assert 'href="/store-static/store.css"' in html and 'class="store-hero"' in html
    assert (
        'src="/store-static/store.js"' in html
        and "http://" not in html.replace("http://127.0.0.1", "")
        and "https://" not in html
    )


def test_a_search_shows_ten_results_with_price_promotion_and_availability(shop, front):
    _, text = first_query(front)
    html = open_session(shop, text).text
    assert len(product_ids(html)) == 10 and "results for" in html
    assert html.count("In stock") + html.count("Out of stock") == 10 and re.search(r"\$\d+\.\d\d", html)
    assert "rca_session=" in shop.cookies.jar.__repr__() or shop.cookies.get("rca_session")


def test_a_search_is_recorded_by_the_server_with_the_session(shop, front):
    query_id, text = first_query(front)
    open_session(shop, text)
    (event,) = front.events.events()
    assert (event.type, event.query_id, event.source, event.session_id) == (
        SEARCH,
        query_id,
        "demo-user",
        shop.cookies.get("rca_session"),
    )


def test_what_is_typed_need_not_match_a_query_exactly(shop, front):
    _, text = first_query(front)
    partial = text.split()[0].upper()
    assert len(product_ids(open_session(shop, partial).text)) == 10


def test_a_search_with_no_match_says_so_and_offers_suggestions(shop):
    html = shop.get("/store", params={"q": "zzzzqqqq"}).text
    assert "Nothing matches" in html and 'role="alert"' in html and "Popular searches" in html


def test_what_is_typed_is_shown_as_text_not_as_markup(shop):
    html = shop.get("/store", params={"q": '<script>alert("x")</script>'}).text
    assert "<script>alert" not in html and "&lt;script&gt;" in html


def test_a_product_page_shows_price_availability_delivery_and_the_button(shop, front):
    _, text = first_query(front)
    pid = product_ids(open_session(shop, text).text)[0]
    html = shop.get(f"/store/product/{pid}").text
    assert re.search(r"\$\d+\.\d\d", html) and 'id="add-to-cart"' in html and "Delivery: free for carts of $50.00" in html
    assert "In stock" in html or "Out of stock" in html


def test_an_unavailable_product_has_a_disabled_button(shop, front):
    world = front.world
    row = int(world.unavailable.nonzero()[0][0])
    html = shop.get(f"/store/product/{int(world.catalog.product_ids[row])}").text
    assert "Out of stock" in html and re.search(r"<button[^>]*disabled", html)


def test_an_unknown_product_is_a_polite_404(shop):
    response = shop.get("/store/product/999999999")
    assert response.status_code == 404 and "does not exist" in response.text


def event(shop, **body):
    return shop.post("/shop/event", json={"product_id": body.pop("product_id"), **body})


def available_product(front):
    world = front.world
    return int(world.catalog.product_ids[(~world.unavailable).nonzero()[0][0]])


def test_an_event_needs_a_session(shop, front):
    assert event(shop, type="click", product_id=available_product(front)).status_code == 400


def test_a_click_is_recorded_with_its_query_and_position(shop, front):
    query_id, text = first_query(front)
    open_session(shop, text)
    pid = available_product(front)
    assert event(shop, type="click", product_id=pid, query_id=query_id, position=3).json() == {"status": "recorded"}
    click = [e for e in front.events.events() if e.type == CLICK][0]
    assert (click.product_id, click.query_id, click.position, click.source) == (pid, query_id, 3, "demo-user")


def test_adding_to_the_cart_shows_the_cart_and_the_delivery_fee(shop, front):
    open_session(shop, first_query(front)[1])
    answer = event(shop, type="add_to_cart", product_id=available_product(front)).json()
    assert answer["status"] == "added" and answer["cart"]["items"] == 1 and answer["cart"]["value"] > 0
    expected_fee = front.world.delivery_fee(answer["cart"]["value"])
    assert answer["cart"]["delivery_fee"] == expected_fee
    assert [e.type for e in front.events.events()][-1] == ADD_TO_CART


def test_the_delivery_fee_disappears_once_the_cart_reaches_the_threshold(shop, front):
    open_session(shop, first_query(front)[1])
    pid, fee = available_product(front), None
    for _ in range(200):
        fee = event(shop, type="add_to_cart", product_id=pid).json()["cart"]["delivery_fee"]
        if fee == 0:
            break
    assert fee == 0


def test_an_unavailable_item_cannot_be_added_and_is_recorded_as_blocked(shop, front):
    open_session(shop, first_query(front)[1])
    row = int(front.world.unavailable.nonzero()[0][0])
    response = event(shop, type="add_to_cart", product_id=int(front.world.catalog.product_ids[row]))
    assert response.status_code == 409 and response.json() == {"error": "Out of stock"}
    assert front.events.events()[-1].type == ADD_TO_CART_BLOCKED and front.carts == {}


@pytest.mark.parametrize(
    "body", [{"type": "purchase"}, {"type": "click", "source": "simulated"}, {"type": "click", "position": 11}]
)
def test_a_bad_event_is_refused(shop, front, body):
    open_session(shop, first_query(front)[1])
    assert event(shop, product_id=available_product(front), **body).status_code == 422


def test_an_event_for_an_unknown_product_is_refused(shop, front):
    open_session(shop, first_query(front)[1])
    assert event(shop, type="click", product_id=999999999).status_code == 404


def test_the_live_funnel_reflects_what_the_page_did_and_marks_the_latest_bucket(shop, front):
    open_session(shop, first_query(front)[1])
    pid = available_product(front)
    event(shop, type="click", product_id=pid)
    event(shop, type="add_to_cart", product_id=pid)
    live = shop.get("/shop/funnel/live").json()
    latest = live["latest"]
    assert (latest["sessions"], latest["searches"], latest["clicks"], latest["carts"], latest["kpi"]) == (1, 1, 1, 1, 1.0)
    assert latest["provisional"] is True and len(live["buckets"]) == 12


def test_a_search_that_takes_too_long_is_given_up_on_and_counted(shop, front):
    front.world.deploy("search", "9.9.9", 100.0, "operator", "slow deploy", True)
    front.shopping.timeout_seconds = 0.05
    response = shop.get("/store", params={"q": first_query(front)[1]})
    assert response.status_code == 504 and "took too long" in response.text
    assert front.search.counters["timeouts"] == 1 and front.events.events() == []


def test_the_storefront_shows_what_an_injected_fault_does_and_a_fix_undoes_it(shop, front):
    """The plan's demo: inject a fault, search again and see it worse, fix it through the admin API and see it recover."""
    _, text = first_query(front, "apparel")
    html = open_session(shop, text).text
    before = html.count("Out of stock")
    shop.post("/operator/inject", json={"incident": "CL-02"})
    broken = shop.get("/store", params={"q": text}).text.count("Out of stock")
    assert broken > before
    shop.post("/admin/inventory/resync", json={"categories": ["apparel"], "approver": "Asha"}, headers={"Idempotency-Key": "fix"})
    assert shop.get("/store", params={"q": text}).text.count("Out of stock") == before


def test_the_storefront_answers_503_when_there_is_no_catalog(data_dir):
    from fastapi.testclient import TestClient

    from rca.shop.app import app

    with TestClient(app) as client:
        assert client.get("/store").status_code == 503 and client.get("/shop/funnel/live").status_code == 503


def test_the_console_can_embed_the_storefront_in_a_frame(shop, front):
    """The investigator console shows this page in an iframe (screen S8), so nothing may forbid framing it."""
    for path in ("/store", f"/store/product/{available_product(front)}"):
        headers = shop.get(path).headers
        assert "x-frame-options" not in headers and "frame-ancestors" not in headers.get("content-security-policy", "")
