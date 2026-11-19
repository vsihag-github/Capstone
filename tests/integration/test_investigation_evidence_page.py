"""Real saved evidence is rendered, errors are explicit and follow-up stays gated."""

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from rca.agent.store import InvestigationStore
from rca.console.app import app
from rca.core.clock import FakeClock
from rca.tools import Evidence, Status


def test_tool_calls_have_collapsible_persisted_results_and_safe_text(tmp_path):
    store = InvestigationStore(tmp_path / "investigator.db", FakeClock(datetime(2026, 1, 1, tzinfo=UTC)))
    store.start("INV-1", "1")
    store.claim("INV-1")
    store.event("INV-1", "tool_called", {"tool": "change_log", "signals": ["ranking.change_in_log"]})
    record = Evidence(
        tool="change_log",
        args={"start": "2026-01-01", "end": "2026-01-02"},
        as_of="2026-01-02",
        status=Status.ERROR,
        summary="the arguments are not valid: <script>alert(1)</script>",
        reason="invalid arguments",
        data={"untrusted": "<img src=x onerror=alert(1)>"},
    )
    evidence_id = store.add_evidence("INV-1", record)
    store.checkpoint("INV-1", "checks", [evidence_id], tool_calls=1)
    store.finish_incomplete("INV-1", "no verdict: re-test and labels not implemented")
    previous = app.state.investigations
    app.state.investigations = store
    try:
        page = TestClient(app).get("/investigations/INV-1")
        assert page.status_code == 200
        assert "Called change_log" in page.text and "ranking.change_in_log" in page.text
        assert "<details" in page.text and "<summary" in page.text
        assert "change_log — error" in page.text
        assert "invalid arguments" in page.text and "INV-1:E1" in page.text
        assert "&lt;script&gt;" in page.text and "<script>" not in page.text
        assert "<img src=x" not in page.text
        assert "Stopped without diagnosis." in page.text
        assert "no verdict: re-test and labels not implemented" in page.text
        assert 'id="followup-question"' in page.text and "Ask question — unavailable" in page.text
        assert "disabled" in page.text and "only after a validated investigation report" in page.text
    finally:
        app.state.investigations = previous
