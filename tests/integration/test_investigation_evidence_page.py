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
        assert "Tool: <code>change_log</code>" in page.text and "ranking.change_in_log" in page.text
        assert "<details" in page.text and "<summary" in page.text
        assert "View arguments and recorded result for change_log" in page.text
        assert "no HTTP model request was sent" in page.text and "Evidence only — no diagnosis" in page.text
        assert "the arguments are not valid:" in page.text
        assert "invalid arguments" in page.text and "INV-1:E1" in page.text
        assert "&lt;script&gt;" in page.text and "<script>" not in page.text
        assert "<img src=x" not in page.text
        assert "Stopped without diagnosis" in page.text
        assert "no verdict: re-test and labels not implemented" in page.text
        assert 'id="followup-question"' in page.text and "Ask question — unavailable" in page.text
        assert "disabled" in page.text and "require a finalized investigation report" in page.text
    finally:
        app.state.investigations = previous


def test_ranking_attempts_show_revisions_and_rejection_without_claiming_diagnosis(tmp_path):
    store = InvestigationStore(tmp_path / "investigator.db", FakeClock(datetime(2026, 1, 1, tzinfo=UTC)))
    store.start("INV-8", "8")
    store.claim("INV-8")
    store.event("INV-8", "model_call_started", {"purpose": "rank_causes", "revision": 0})
    store.record_model_calls("INV-8", 1)
    store.event("INV-8", "model_call_finished", {"purpose": "rank_causes", "revision": 0})
    store.event("INV-8", "ranking_proposed", {
        "revision": 0, "proposal": {"abstain": False, "candidates": [
            {"cause": "latency", "confidence": "high"}]},
        "validation_errors": ["unsupported citation for latency: INV-8:E1 <script>alert(1)</script>"],
    })
    store.event("INV-8", "model_call_started", {"purpose": "rank_causes", "revision": 1})
    store.record_model_calls("INV-8", 1)
    store.event("INV-8", "model_call_finished", {"purpose": "rank_causes", "revision": 1})
    store.event("INV-8", "ranking_proposed", {
        "revision": 1, "proposal": {"abstain": False, "candidates": [
            {"cause": "latency", "confidence": "medium"}, {"cause": "inventory", "confidence": "low"}]},
        "validation_errors": ["ranked cause needs cited supporting evidence: latency"],
    })
    store.request_human_review("INV-8", "model ranking failed validation after one revision")
    previous = app.state.investigations
    app.state.investigations = store
    try:
        response = TestClient(app).get("/investigations/INV-8")
        assert response.status_code == 200
        assert "2 recorded" in response.text
        assert "Initial ranking" in response.text and "Revision 1 after validation feedback" in response.text
        assert "latency (high)" in response.text and "latency (medium), inventory (low)" in response.text
        assert "Rejected — 1 issue(s). No accepted diagnosis." in response.text
        assert "ranked cause needs cited supporting evidence: latency" in response.text
        assert "&lt;script&gt;" in response.text and "<script>" not in response.text
    finally:
        app.state.investigations = previous


def test_historical_duplicate_start_and_tool_error_remain_visible(tmp_path):
    store = InvestigationStore(tmp_path / "investigator.db", FakeClock(datetime(2026, 1, 1, tzinfo=UTC)))
    store.start("INV-2", "2")
    store.claim("INV-2")
    store.event("INV-2", "investigation_started", {})  # old duplicate event, not a second run
    store.event("INV-2", "tool_called", {"tool": "search_docs", "signals": []})
    store.add_evidence("INV-2", Evidence(tool="search_docs", args={"query": "incident"},
                                        as_of="2026-01-01", status=Status.OK, summary="Found reference documents"))
    store.event("INV-2", "tool_called", {"tool": "inventory_stats", "signals": ["inventory.unavailable_rise"]})
    store.add_evidence("INV-2", Evidence(tool="inventory_stats", args={"kind": "bad"},
                                        as_of="2026-01-01", status=Status.ERROR, summary="invalid arguments"))
    previous = app.state.investigations
    app.state.investigations = store
    try:
        page = TestClient(app).get("/investigations/INV-2")
        assert page.status_code == 200
        assert page.text.count("Evidence collection started") == 2
        assert "duplicate historical start event" in page.text
        assert page.text.count("Tool: <code>search_docs</code>") == 1
        assert page.text.count("Tool: <code>inventory_stats</code>") == 1
        assert "no HTTP model request was sent" in page.text
        assert "inventory.unavailable_rise" in page.text and "invalid arguments" in page.text
    finally:
        app.state.investigations = previous
