"""The case view remains readable and operable in a real browser, not just rendered HTML."""

from rca.console.app import app


def test_case_first_and_disclosures_work_with_pointer_and_keyboard(app_server, page, run_axe):
    # Isolated app_server fixture uses a disposable test database, never the live demo.
    store = app.state.investigations
    assert store.start("INV-browser-reading", "browser-incident")
    assert store.claim("INV-browser-reading")
    store.event("INV-browser-reading", "ranking_proposed", {
        "revision": 0, "proposal": {"abstain": False, "candidates": [{"cause": "ranking", "confidence": "low",
                                                      "supports": [], "contradicts": []}]},
        "validation_errors": ["missing cited support"],
    })
    store.event("INV-browser-reading", "ranking_proposed", {
        "revision": 1, "proposal": {"abstain": False, "candidates": [{"cause": "latency", "confidence": "medium",
                                                      "supports": [], "contradicts": []}]},
        "validation_errors": ["needs a corroborating metric"],
    })
    store.request_human_review("INV-browser-reading", "ranking needs cited evidence")
    page.goto(app_server.investigator_url + "/investigations/INV-browser-reading")
    assert page.locator("#trace-title").is_visible()
    assert "INV-browser-reading" in page.locator("#trace-title").inner_text()
    assert page.get_by_role("heading", name="No validated ranking · no diagnosis").is_visible()
    assert page.locator("#trace-title").bounding_box()["y"] < page.locator("#reviews-title").bounding_box()["y"]
    assert page.locator("#trace-title").bounding_box()["y"] < page.locator("#saved-investigations").bounding_box()["y"]
    proposals = page.locator("#ranking-details > details")
    assert proposals.count() == 2
    assert proposals.first.get_attribute("open") is None
    assert proposals.last.get_attribute("open") is not None
    assert page.get_by_text("needs a corroborating metric", exact=True).is_visible()
    assert not page.get_by_text("missing cited support", exact=True).is_visible()
    proposals.first.locator(":scope > summary").click()
    assert page.get_by_text("missing cited support", exact=True).is_visible()
    proposals.first.locator(":scope > summary").focus()
    page.keyboard.press("Enter")
    assert proposals.first.get_attribute("open") is None
    trace = page.locator("#event-trace")
    assert trace.get_attribute("open") is None
    trace.locator(":scope > summary").click()
    assert trace.get_attribute("open") is not None
    trace.locator(":scope > summary").focus()
    page.keyboard.press("Enter")
    assert trace.get_attribute("open") is None
    for width, height in ((1280, 900), (390, 844)):
        page.set_viewport_size({"width": width, "height": height})
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        run_axe(page)
