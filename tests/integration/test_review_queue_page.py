"""Pending human review is visible, read-only, and never passed off as a diagnosis."""

from fastapi.testclient import TestClient

from rca.agent.store import InvestigationStore
from rca.console.app import app


def test_review_queue_has_reason_and_no_approval_control(tmp_path):
    store = InvestigationStore(tmp_path / "investigator.db")
    assert store.start("INV-review", "incident-1")
    assert store.claim("INV-review")
    store.request_human_review("INV-review", "LLM ranking did not pass citation checks")
    previous = app.state.investigations
    app.state.investigations = store
    try:
        client = TestClient(app)
        listing = client.get("/investigations")
        detail = client.get("/investigations/INV-review")
        assert listing.status_code == detail.status_code == 200
        assert "Human review required — no diagnosis yet" in listing.text
        assert "UNVERIFIED DEMO REVIEW" in detail.text
        assert "LLM ranking did not pass citation checks" in detail.text
        assert "Review requests are read-only" in detail.text
        assert "approve" not in detail.text.lower()
    finally:
        app.state.investigations = previous
