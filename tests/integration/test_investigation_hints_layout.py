"""Historical RAG is readable and remains explicitly untrusted in the investigator UI."""

from datetime import UTC, datetime
from html.parser import HTMLParser

from fastapi.testclient import TestClient

from rca.agent.store import InvestigationStore
from rca.console.app import app
from rca.core.clock import FakeClock


class Layout(HTMLParser):
    def __init__(self):
        super().__init__()
        self.sections = {}
        self.cards = []
        self.in_hints = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "section" and attrs.get("aria-labelledby"):
            self.sections[attrs["aria-labelledby"]] = attrs.get("class", "")
            self.in_hints = attrs["aria-labelledby"] == "hints-title"
        if self.in_hints and tag == "li" and "historical-card" in attrs.get("class", ""):
            self.cards.append(attrs)

    def handle_endtag(self, tag):
        if tag == "section" and self.in_hints:
            self.in_hints = False


def test_historical_hints_are_separate_readable_cards_with_safe_excerpts(tmp_path):
    store = InvestigationStore(tmp_path / "investigator.db", FakeClock(datetime(2026, 1, 1, tzinfo=UTC)))
    store.start("INV-hints", "23")
    store.claim("INV-hints")
    store.event("INV-hints", "historical_hints_result", {
        "query": "incident symptoms; stage: add_to_cart", "as_of": "2025-12-31", "status": "ok", "version": "v1",
        "documents": [
            {"id": "old-01", "date": "2025-01-01", "type": "incident", "text": "A <script>alert(1)</script> past incident"},
            {"id": "old-02", "date": "2025-02-01", "type": "incident", "text": "Different earlier incident"},
        ],
    })
    previous = app.state.investigations
    app.state.investigations = store
    try:
        page = TestClient(app).get("/investigations/INV-hints")
    finally:
        app.state.investigations = previous
    assert page.status_code == 200
    layout = Layout()
    layout.feed(page.text)
    for section in ("at-a-glance", "ranking-title", "hints-title", "review-response-title"):
        if section in layout.sections:
            assert "investigation-panel" in layout.sections[section]
    assert len(layout.cards) == 2
    assert 'aria-label="Historical references"' in page.text
    assert 'datetime="2025-01-01"' in page.text
    assert "Search queries" in page.text and "Index details" in page.text
    assert "Historical hint only; not proof of this cause." in page.text
    assert "&lt;script&gt;" in page.text and "<script>" not in page.text
    assert page.text.count("Read excerpt") == 2
    assert "They do not establish the cause of this incident or authorize a fix." in page.text


def test_historical_hints_missing_data_is_explicit(tmp_path):
    store = InvestigationStore(tmp_path / "investigator.db", FakeClock(datetime(2026, 1, 1, tzinfo=UTC)))
    store.start("INV-empty", "24")
    store.claim("INV-empty")
    store.event("INV-empty", "historical_hints_result", {"status": "no_data", "reason": "no matching dates",
                                                     "documents": [], "version": None})
    previous = app.state.investigations
    app.state.investigations = store
    try:
        page = TestClient(app).get("/investigations/INV-empty")
    finally:
        app.state.investigations = previous
    assert page.status_code == 200
    assert "No dated historical hints returned. no matching dates" in page.text
    assert "Version: unavailable" in page.text
