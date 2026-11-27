"""Real saved evidence is rendered, errors are explicit and follow-up stays gated."""

from datetime import UTC, datetime
from html.parser import HTMLParser

from fastapi.testclient import TestClient

from rca.agent.store import InvestigationStore
from rca.console.app import app
from rca.core.clock import FakeClock
from rca.llm.gateway import CallLog
from rca.tools import Evidence, Status


class TraceStructure(HTMLParser):
    def __init__(self):
        super().__init__()
        self.details = 0
        self.groups = []
        self.open_groups = []

    def handle_starttag(self, tag, attrs):
        if tag == "details":
            self.details += 1
        if tag == "summary":
            self.groups.append("")
            self.open_groups.append(self.details)

    def handle_endtag(self, tag):
        if tag == "details":
            self.details -= 1
        if tag == "summary":
            self.open_groups.pop()

    def handle_data(self, data):
        if self.open_groups:
            self.groups[-1] += data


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


def test_scroll_friendly_trace_groups_keep_events_and_decisions_visible(tmp_path):
    store = InvestigationStore(tmp_path / "investigator.db", FakeClock(datetime(2026, 1, 1, tzinfo=UTC)))
    store.start("INV-3", "3")
    store.claim("INV-3")
    for number in range(3):
        tool = f"read_tool_{number}"
        store.event("INV-3", "tool_called", {"tool": tool, "signals": []})
        store.add_evidence("INV-3", Evidence(tool=tool, args={}, as_of="2026-01-01",
                                             status=Status.ERROR if number == 2 else Status.OK, summary=tool))
    store.event("INV-3", "step_finished", {"step": "checks"})
    for signal, label in (("price.change_in_log", "supports"), ("inventory.unavailable_rise", "contradicts")):
        store.event("INV-3", "evidence_labelled", {"signal": signal, "label": label, "evidence_ids": []})
    store.event("INV-3", "model_call_finished", {"error": "model unavailable"})
    store.finish_incomplete("INV-3", "no diagnosis")
    previous = app.state.investigations
    app.state.investigations = store
    try:
        response = TestClient(app).get("/investigations/INV-3")
        assert response.status_code == 200
        structure = TraceStructure()
        structure.feed(response.text)
        assert any("Tool calls · 3 recorded · 1 not OK" in group for group in structure.groups)
        assert any("Signal labels · 2 checked · 1 support · 1 contradict" in group for group in structure.groups)
        assert response.text.count("Tool: <code>read_tool_") == 3
        assert "LLM call finished" in response.text and "Stopped without diagnosis" in response.text
        assert 'href="#event-trace"' in response.text
        assert '<summary class="cursor-pointer text-xl font-semibold">Saved investigations' in response.text
        assert structure.details == 0  # nested tool details and trace groups close correctly
    finally:
        app.state.investigations = previous


def test_llm_exchange_is_displayed_beside_its_call_not_in_a_separate_section(tmp_path):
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
        assert "Model ranking attempts" not in response.text
        assert response.text.count("Base URL, request and response were not recorded for this historical call") == 2
        assert "unsupported citation for latency" in response.text
        assert "&lt;script&gt;" in response.text and "<script>" not in response.text
    finally:
        app.state.investigations = previous


def test_ranking_summary_precedes_collapsed_audit_and_keeps_each_issue(tmp_path):
    store = InvestigationStore(tmp_path / "investigator.db", FakeClock(datetime(2026, 1, 1, tzinfo=UTC)))
    store.start("INV-10", "10")
    store.claim("INV-10")
    store.event("INV-10", "ranking_proposed", {"revision": 0, "proposal": {"abstain": False,
        "candidates": [{"cause": "price_promo", "confidence": "medium", "supports": ["price.change_in_log"],
                        "contradicts": [], "rationale": "price changed near onset"}]},
        "validation_errors": ["unacknowledged counter-evidence", "no cited support for alternative"]})
    store.request_human_review("INV-10", "model ranking failed validation")
    previous = app.state.investigations
    app.state.investigations = store
    try:
        page = TestClient(app).get("/investigations/INV-10")
        assert page.status_code == 200
        assert page.text.index("At a glance") < page.text.index("4 · Model ranking")
        assert page.text.index("4 · Model ranking") < page.text.index("Expand technical event trace")
        assert "Latest top candidate: <strong>price_promo</strong> (unverified)" in page.text
        assert "Rejected (2 issue(s))" in page.text
        assert "Expand 2 validation issue(s)" in page.text
        assert "unacknowledged counter-evidence</li>" in page.text
        assert "no cited support for alternative</li>" in page.text
        assert '<details id="event-trace"' in page.text
        assert "Model ranking proposed — unverified" in page.text  # retained within audit
    finally:
        app.state.investigations = previous


def test_inconclusive_report_and_historical_hints_are_visibly_not_a_diagnosis(tmp_path):
    store = InvestigationStore(tmp_path / "investigator.db", FakeClock(datetime(2026, 1, 1, tzinfo=UTC)))
    store.start("INV-hints", "23")
    store.claim("INV-hints")
    store.event("INV-hints", "historical_hints_result", {
        "query": "incident symptoms", "as_of": "2025-12-31", "status": "ok", "version": "v1",
        "documents": [{"id": "old-case", "date": "2025-01-01", "type": "incident",
                       "text": "<script>alert(1)</script>", "historical_hint_only": True}],
    })
    store.finish_report("INV-hints", {"incident_id": "23", "outcome": "inconclusive", "validated": False,
                       "retest": {"status": "confirmed"}, "reason": "cause not established"})
    previous = app.state.investigations
    app.state.investigations = store
    try:
        page = TestClient(app).get("/investigations/INV-hints")
        assert page.status_code == 200
        assert "Inconclusive evidence report" in page.text
        assert "Historical RAG hints — not incident evidence" in page.text
        assert "old-case" in page.text and "Historical hint only; not proof" in page.text
        assert "&lt;script&gt;" in page.text and "<script>" not in page.text
        assert "Remediation is unavailable" in page.text
    finally:
        app.state.investigations = previous


def test_filtered_ranking_shows_raw_errors_and_validated_survivor(tmp_path):
    store = InvestigationStore(tmp_path / "investigator.db", FakeClock(datetime(2026, 1, 1, tzinfo=UTC)))
    store.start("INV-filtered", "filtered")
    store.claim("INV-filtered")
    raw = {"abstain": False, "candidates": [
        {"cause": "price_promo", "confidence": "low", "supports": ["price.change_in_log"],
         "contradicts": [], "rationale": "Logged change"},
        {"cause": "inventory", "confidence": "low", "supports": [], "contradicts": [], "rationale": "No support"}]}
    store.event("INV-filtered", "ranking_proposed", {"revision": 0, "proposal": raw,
                "validation_errors": ["ranked cause needs cited supporting evidence: inventory"]})
    store.event("INV-filtered", "ranking_filtered", {"revision": 0, "removed": ["inventory"],
                "proposal": {**raw, "candidates": raw["candidates"][:1]}})
    store.event("INV-filtered", "ranking_validated", {"order": ["price_promo"]})
    previous = app.state.investigations
    app.state.investigations = store
    try:
        page = TestClient(app).get("/investigations/INV-filtered")
        assert page.status_code == 200
        assert "Validated ranking top candidate: <strong>price_promo</strong> (not a diagnosis)" in page.text
        assert "Code excluded candidates without cited supports: inventory" in page.text
        assert "ranked cause needs cited supporting evidence: inventory" in page.text
        assert "Unsupported candidates excluded by code" in page.text
        assert "Ranking validated — hypotheses only" in page.text
        assert "Latest validation:" not in page.text
    finally:
        app.state.investigations = previous


def test_saved_http_exchange_appears_at_call_in_trace_and_redacts_secret(tmp_path):
    path = tmp_path / "investigator.db"
    store = InvestigationStore(path, FakeClock(datetime(2026, 1, 1, tzinfo=UTC)))
    store.start("INV-9", "9")
    store.claim("INV-9")
    store.event("INV-9", "model_call_started", {"purpose": "rank_causes", "revision": 0})
    log = CallLog(path)
    from rca.llm.client import Reply

    log.write("INV-9", "rank_causes", 1, 20, Reply('{"ok":true}', "stop", 20, 4), 0, 12, "ok",
              request={"messages": [{"content": "Bearer secret-key"}], "model": "demo"},
              base_url="https://user:pass@example.test/v1?token=secret-key", secret="secret-key")
    store.record_model_calls("INV-9", 1)
    store.event("INV-9", "model_call_finished", {"purpose": "rank_causes", "revision": 0})
    previous = app.state.investigations
    app.state.investigations = store
    try:
        page = TestClient(app).get("/investigations/INV-9")
        assert page.status_code == 200
        assert "Model ranking attempts" not in page.text and "Open detector incidents" not in page.text
        assert "Base URL: <code class=\"break-all\">https://example.test/v1</code>" in page.text
        assert "View LLM request and response" in page.text and "Request body" in page.text
        assert "ok" in page.text and "secret-key" not in page.text and "user:pass" not in page.text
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
        assert page.text.count("Evidence collection started") == 1
        assert "Expand start/resume bookkeeping · 1 record" in page.text
        assert "evidence collection resumed" in page.text
        assert page.text.count("Tool: <code>search_docs</code>") == 1
        assert page.text.count("Tool: <code>inventory_stats</code>") == 1
        assert "no HTTP model request was sent" in page.text
        assert "inventory.unavailable_rise" in page.text and "invalid arguments" in page.text
    finally:
        app.state.investigations = previous
