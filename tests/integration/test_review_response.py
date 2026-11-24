"""Review form records a response, without inventing a model verdict."""

import re

from fastapi.testclient import TestClient

from rca.agent.store import InvestigationStore
from rca.console.app import app
from rca.console.investigations import safe_review_note


def _pending(tmp_path):
    store = InvestigationStore(tmp_path / "investigator.db")
    store.start("INV-review", "5")
    store.claim("INV-review")
    store.request_human_review("INV-review", "language model not configured")
    return store


def _form(page):
    return {
        "review_token": re.search(r'name="review_token" value="([^"]+)"', page.text).group(1),
        "expected_event_seq": re.search(r'name="expected_event_seq" value="([^"]+)"', page.text).group(1),
        "reviewer": "Neha", "note": "Insufficient verified evidence to decide a cause", "decision": "note",
    }


def test_local_review_note_and_inconclusive_are_audited_without_diagnosis(tmp_path):
    store = _pending(tmp_path)
    previous = app.state.investigations
    app.state.investigations = store
    try:
        client = TestClient(app, base_url="http://127.0.0.1:8200", client=("127.0.0.1", 50000))
        url = "/investigations/INV-review"
        form = _form(client.get(url))
        assert client.post(url + "/review", data=form, follow_redirects=False).status_code == 303
        assert store.get("INV-review")["state"] == "awaiting_human_review"  # other errors still require manual review
        assert store.get("INV-review")["report"] is None and store.get("INV-review")["outcome"] is None
        assert client.post(url + "/review", data=form).status_code == 409  # stale form cannot duplicate decisions
        refreshed = _form(client.get(url))
        refreshed["decision"] = "inconclusive"
        assert client.post(url + "/review", data=refreshed, follow_redirects=False).status_code == 303
        assert store.get("INV-review")["state"] == "incomplete"
        assert [e["type"] for e in store.events_after(0, "INV-review")].count("review_responded") == 2
        assert "Insufficient verified evidence" in client.get(url).text
        assert client.post(url + "/review", data=refreshed).status_code == 409
    finally:
        app.state.investigations = previous


def test_pre_network_failure_note_automatically_queues_a_config_gated_retry(tmp_path):
    store = _pending(tmp_path)
    store.event("INV-review", "ranking_ready", {"retest": "confirmed"})
    store.event("INV-review", "model_call_started", {"purpose": "rank_causes"})
    store.event("INV-review", "model_call_finished", {"error": "language model not configured"})
    previous = app.state.investigations
    app.state.investigations = store
    try:
        client = TestClient(app, base_url="http://127.0.0.1:8200", client=("127.0.0.1", 50000))
        url = "/investigations/INV-review"
        form = _form(client.get(url))
        form["note"] = "I have configured the model locally"
        assert client.post(url + "/review", data=form).status_code == 200
        assert store.get("INV-review")["state"] == "awaiting_model_configuration"
        assert store.next_model_retry()["id"] == "INV-review"
        assert store.request_model_retry("INV-review", int(form["expected_event_seq"])) is False
        assert store.get("INV-review")["model_calls"] == 0
    finally:
        app.state.investigations = previous


def test_saved_credentials_are_not_rendered_in_trace(tmp_path):
    store = _pending(tmp_path)
    note = "export LLM_API_KEY=test-do-not-print"
    seq = store.events_after(0, "INV-review")[-1]["seq"]
    assert store.respond_to_review("INV-review", "Neha", note, "note", seq)
    previous = app.state.investigations
    app.state.investigations = store
    try:
        page = TestClient(app).get("/investigations/INV-review")
        assert page.status_code == 200 and "test-do-not-print" not in page.text
        assert "may contain credentials" in page.text
        assert "test-do-not-print" not in safe_review_note(note)
    finally:
        app.state.investigations = previous


def test_existing_review_response_can_request_one_retry_from_the_page(tmp_path):
    store = _pending(tmp_path)
    store.event("INV-review", "ranking_ready", {"retest": "confirmed"})
    store.event("INV-review", "model_call_started", {"purpose": "rank_causes"})
    store.event("INV-review", "model_call_finished", {"error": "language model not configured"})
    # Persist an earlier-version note: old code logged review_responded but left review pending.
    store.event("INV-review", "review_responded", {
        "decision": "note", "reviewer": "Neha", "note": "Saved earlier",
    })
    previous = app.state.investigations
    app.state.investigations = store
    try:
        client = TestClient(app, base_url="http://127.0.0.1:8200", client=("127.0.0.1", 50000))
        url = "/investigations/INV-review"
        page = client.get(url)
        assert "Request one model retry" in page.text
        data = _form(page)
        assert client.post(url + "/retry-model", data=data, follow_redirects=False).status_code == 303
        assert store.get("INV-review")["state"] == "awaiting_model_configuration"
        assert "Retry requested" in client.get(url).text
        assert client.post(url + "/retry-model", data=data).status_code == 409
    finally:
        app.state.investigations = previous


def test_review_requires_local_form_token_and_disallows_unvalidated_diagnosis(tmp_path):
    store = _pending(tmp_path)
    previous = app.state.investigations
    app.state.investigations = store
    try:
        local = TestClient(app, base_url="http://127.0.0.1:8200", client=("127.0.0.1", 50000))
        url = "/investigations/INV-review/review"
        form = _form(local.get("/investigations/INV-review"))
        assert local.post(url, data={**form, "review_token": "wrong"}).status_code == 403
        assert local.post(url, data=form, headers={"Origin": "https://attacker.example"}).status_code == 403
        assert local.post(url, data=form, headers={"Host": "attacker.example"}).status_code == 403
        remote = TestClient(app, client=("192.0.2.10", 50000))
        assert remote.post(url, data=form).status_code == 403
        assert local.post(url, data={**form, "decision": "approve"}).status_code == 422
        assert local.post(url, data={**form, "note": ""}).status_code == 422
        assert store.get("INV-review")["state"] == "awaiting_human_review"
        assert not any(e["type"] == "review_responded" for e in store.events_after(0, "INV-review"))
    finally:
        app.state.investigations = previous
