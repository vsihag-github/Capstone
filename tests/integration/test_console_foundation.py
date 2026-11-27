"""Real ASGI console rendering and SSE cursor replay, without running an investigator."""

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

from fastapi.testclient import TestClient

from rca.agent.store import InvestigationStore
from rca.console.app import app
from rca.console.investigations import stream_events
from rca.core.clock import FakeClock


def test_read_only_investigations_page_and_escaping(tmp_path):
    store = InvestigationStore(tmp_path / "investigator.db", FakeClock(datetime(2026, 1, 1, tzinfo=UTC)))
    assert store.start("INV-<script>", "INC-1")
    store.event("INV-<script>", "step_started", {"untrusted": "<script>alert(1)</script>"})
    previous = app.state.investigations
    app.state.investigations = store
    try:
        client = TestClient(app)
        response = client.get("/investigations")
        assert response.status_code == 200
        assert "Evidence trace and unverified human responses" in response.text
        assert "<script>" not in response.text
        detail = client.get("/investigations/INV-%3Cscript%3E")
        assert detail.status_code == 200 and "Checklist started" in detail.text
        assert "5 · Remediation grounding" in detail.text
        assert "No retrieval, step ranking, or remediation action can be launched" in detail.text
        assert 'action="/investigations/INV-%3Cscript%3E/remediation"' not in detail.text
        assert client.get("/investigations/unknown").status_code == 404
    finally:
        app.state.investigations = previous


def test_sse_replays_only_events_after_cursor(tmp_path):
    store = InvestigationStore(tmp_path / "investigator.db", FakeClock(datetime(2026, 1, 1, tzinfo=UTC)))
    store.start("INV-1", "INC-1")
    store.event("INV-1", "step_started", {"step": "checks"})
    previous = app.state.investigations
    app.state.investigations = store

    async def first_event():
        request = SimpleNamespace(app=app, headers={"last-event-id": "1"}, is_disconnected=lambda: asyncio.sleep(0, result=False))
        response = await stream_events(request, "INV-1")
        stream = response.body_iterator
        try:
            return await anext(stream)
        finally:
            await stream.aclose()

    try:
        item = asyncio.run(first_event())
        assert "id: 2\n" in item and '"type": "step_started"' in item
        assert "investigation_queued" not in item
    finally:
        app.state.investigations = previous
