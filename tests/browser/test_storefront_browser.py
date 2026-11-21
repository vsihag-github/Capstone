"""The storefront in a real browser: it works, it asks for nothing outside the machine, and it passes axe (plan step 2)."""

import re

import pytest


@pytest.fixture
def query_text(shop_server):
    return shop_server.state.storefront.world.catalog.query_text[0]


def test_the_page_asks_for_nothing_outside_the_machine_through_a_whole_shopping_trip(shop_server, page, query_text):
    asked = []
    page.on("request", lambda request: asked.append(request.url))
    page.goto(shop_server.url + "/store")
    page.fill("#q", query_text)
    page.click("button[type=submit]")
    page.wait_for_selector("ol[aria-label='Search results'] li")
    page.click("ol[aria-label='Search results'] li:first-child a")
    page.wait_for_selector("#add-to-cart")
    page.wait_for_load_state("networkidle")
    outside = [url for url in asked if not url.startswith(shop_server.url)]
    assert len(asked) > 5 and not outside, f"outside requests: {outside}"


def test_a_person_can_search_open_a_product_and_add_it_to_the_cart(shop_server, page, query_text):
    page.goto(shop_server.url + "/store")
    page.fill("#q", query_text)
    page.click("button[type=submit]")
    results = page.locator("ol[aria-label='Search results'] li")
    assert results.count() == 10
    first = results.first
    assert re.search(r"\$\d+\.\d\d", first.inner_text()) and re.search(r"In stock|Out of stock", first.inner_text())
    page.click("ol[aria-label='Search results'] li:first-child a")
    assert page.locator("h1").inner_text()
    button = page.locator("#add-to-cart")
    if button.is_enabled():
        button.click()
        page.wait_for_function("document.getElementById('cart-status').textContent.startsWith('Added to cart')")
        assert "Delivery fee" in page.locator("#cart-status").inner_text()
    else:
        assert "Out of stock" in page.locator("#availability").inner_text()


def test_an_out_of_stock_product_cannot_be_added(shop_server, page):
    world = shop_server.state.storefront.world
    row = int(world.unavailable.nonzero()[0][0])
    page.goto(f"{shop_server.url}/store/product/{int(world.catalog.product_ids[row])}")
    assert page.locator("#add-to-cart").is_disabled() and "Out of stock" in page.locator("#availability").inner_text()


def test_the_funnel_readout_counts_what_this_visitor_did_and_says_the_latest_bucket_is_provisional(shop_server, page, query_text):
    page.goto(shop_server.url + "/store")
    page.fill("#q", query_text)
    page.click("button[type=submit]")
    page.wait_for_selector("ol[aria-label='Search results'] li")
    page.wait_for_function("document.querySelector('[data-field=searches]').textContent !== '0'", timeout=10_000)
    assert "provisional" in page.locator("[data-field=note]").inner_text()


def test_the_pages_have_no_serious_accessibility_violations(shop_server, page, run_axe, query_text):
    page.goto(shop_server.url + "/store")
    run_axe(page)
    page.fill("#q", query_text)
    page.click("button[type=submit]")
    page.wait_for_selector("ol[aria-label='Search results'] li")
    run_axe(page)
    page.click("ol[aria-label='Search results'] li:first-child a")
    page.wait_for_selector("#add-to-cart")
    run_axe(page)


def test_metrics_dashboard_renders_at_desktop_and_mobile(shop_server, page, run_axe):
    page.goto(shop_server.url + "/store/metrics")
    page.wait_for_function("document.querySelector('[data-field=status]').textContent !== 'Loading…'")
    assert page.get_by_role("heading", name="Shop pulse.").is_visible()
    assert page.locator("#conversion-chart").is_visible()
    assert page.locator("#activity-chart").is_visible()
    assert page.locator("[data-field=status]").inner_text() != "Data unavailable"
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    run_axe(page)
    page.get_by_label("Window").select_option("2")
    page.wait_for_function("document.querySelector('#hours').value === '2'")
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    run_axe(page)


def test_storefront_responsive_layout_has_no_horizontal_scroll(shop_server, page, run_axe, query_text):
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(shop_server.url + "/store")
    assert page.locator(".store-hero").is_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    run_axe(page)
    page.fill("#q", query_text)
    page.click("button[type=submit]")
    page.wait_for_selector("ol[aria-label='Search results'] li")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.click("ol[aria-label='Search results'] li:first-child a")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    run_axe(page)


def test_the_page_can_be_used_from_the_keyboard(shop_server, page, query_text):
    page.goto(shop_server.url + "/store")
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.textContent.trim()") == "Skip to content"
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.getAttribute('href')") == "/store/metrics"
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.id") == "q"
    page.keyboard.type(query_text)
    page.keyboard.press("Enter")
    page.wait_for_selector("ol[aria-label='Search results'] li")
