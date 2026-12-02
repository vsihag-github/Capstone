"""Historical hints stay legible and keyboard-accessible in a real browser."""

from datetime import UTC, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from rca.agent.store import InvestigationStore
from rca.console.app import app
from rca.core.clock import FakeClock

CSS = Path(__file__).resolve().parents[2] / "src/rca/console/static/app.css"


def test_historical_cards_and_lighter_sections(page, run_axe, tmp_path):
    store = InvestigationStore(tmp_path / "investigator.db", FakeClock(datetime(2026, 1, 1, tzinfo=UTC)))
    store.start("INV-example", "1")
    store.claim("INV-example")
    store.event("INV-example", "historical_hints_result", {
        "query": "price change after cart decline", "status": "ok", "version": "abcdef1234", "as_of": "2025-12-31",
        "documents": [{"id": "inc-0001", "date": "2025-01-01", "type": "incident",
                       "text": "A historical case with some details.\nA second line of context."}],
    })
    previous = app.state.investigations
    app.state.investigations = store
    try:
        response = TestClient(app).get("/investigations/INV-example")
    finally:
        app.state.investigations = previous
    assert response.status_code == 200
    html = response.text.replace('<link rel="stylesheet" href="/static/app.css">',
                                 f"<style>{CSS.read_text()}</style>")
    page.set_content(html)
    panel = page.locator("#hints-title").locator("xpath=parent::section")
    card = panel.locator(".historical-card")
    assert card.count() == 1
    assert page.evaluate("getComputedStyle(document.querySelector('.investigation-panel')).backgroundColor") == \
           "rgb(169, 203, 237)"
    assert page.evaluate("getComputedStyle(document.querySelector('.historical-card')).backgroundColor") == \
           "rgb(225, 240, 255)"
    run_axe(page)
    card.locator("summary").click()
    assert "A historical case" in card.inner_text()
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    run_axe(page)
