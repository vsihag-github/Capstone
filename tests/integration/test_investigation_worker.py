"""A queued detector incident is collected once; confirmed cases await review without a model."""

import json
from datetime import UTC, datetime

from incident_fixture import alarm, make_manager
from rca.agent import queue, runner
from rca.agent.queue import collect_pending, enqueue_waiting
from rca.agent.retest import Retest
from rca.agent.store import InvestigationStore
from rca.core.clock import FakeClock
from rca.core.spec import load_spec
from rca.detector.service import IncidentService
from tools_fixture import build


def test_worker_collects_queued_incident_without_a_verdict(tmp_path):
    folder = build(tmp_path)
    manager = make_manager(folder)
    incident_id = manager.handle_alarm(alarm("category:apparel")).incident_id
    clock = FakeClock(datetime(2026, 1, 8, 16, 0, tzinfo=UTC))
    store = InvestigationStore(folder / "investigator.db", clock)
    service = IncidentService(manager.store, manager, clock, load_spec())
    assert enqueue_waiting(service, store) == [f"INV-{incident_id}"]
    assert collect_pending(service, store, folder, clock) == f"INV-{incident_id}"
    result = store.get(f"INV-{incident_id}")
    assert result["state"] == "awaiting_human_review" and result["outcome"] is None and result["report"] is None
    records = store.evidence_for(f"INV-{incident_id}")
    assert result["tool_calls"] == len(records) > 0
    assert all("arguments are not valid" not in json.loads(item["record"])["reason"] for item in records)
    assert json.loads(result["checkpoint"])["steps"] == ["checks", "labels"]
    assert collect_pending(service, store, folder, clock) is None
    assert enqueue_waiting(service, store) == []
    assert store.events_after(0, f"INV-{incident_id}")[-1]["type"] == "review_requested"


def test_waiting_retest_does_not_reclaim_or_duplicate_events_until_new_bucket(monkeypatch, tmp_path):
    folder = build(tmp_path)
    manager = make_manager(folder)
    incident_id = manager.handle_alarm(alarm("all")).incident_id
    clock = FakeClock(datetime(2026, 1, 8, 12, 14, tzinfo=UTC))
    store = InvestigationStore(folder / "investigator.db", clock)
    service = IncidentService(manager.store, manager, clock, load_spec())
    investigation_id = f"INV-{incident_id}"
    enqueue_waiting(service, store)
    monkeypatch.setattr(runner, "retest", lambda ctx: Retest(
        "waiting", "all", "2026-01-08T12:05:00", None, reason="waiting for bucket"
    ))
    assert collect_pending(service, store, folder, clock) == investigation_id
    before = store.events_after(0, investigation_id)
    assert store.get(investigation_id)["state"] == "awaiting_retest"
    clock.advance(30)
    assert collect_pending(service, store, folder, clock) is None
    assert store.events_after(0, investigation_id) == before
    clock.advance(30)
    assert collect_pending(service, store, folder, clock) == investigation_id
    after = store.events_after(0, investigation_id)
    assert sum(item["type"] == "investigation_started" for item in after) == 1
    assert sum(item["type"] == "retest_result" for item in after) == 2
    assert sum(item["type"] == "tool_result" for item in after) == store.get(investigation_id)["tool_calls"]


def test_closed_incident_ranking_resume_preserves_checklist(monkeypatch, tmp_path):
    folder = build(tmp_path)
    manager = make_manager(folder)
    incident_id = manager.handle_alarm(alarm("category:apparel")).incident_id
    clock = FakeClock(datetime(2026, 1, 8, 16, 0, tzinfo=UTC))
    store = InvestigationStore(folder / "investigator.db", clock)
    service = IncidentService(manager.store, manager, clock, load_spec())
    investigation_id = f"INV-{incident_id}"
    enqueue_waiting(service, store)
    monkeypatch.setattr(runner, "retest", lambda ctx: Retest("confirmed", "whole", None, None, reason="fresh"))

    async def interrupted(*args, **kwargs):
        raise RuntimeError("simulated crash before model request")

    monkeypatch.setattr(queue, "rank_collected", interrupted)
    import pytest
    with pytest.raises(RuntimeError, match="simulated crash"):
        collect_pending(service, store, folder, clock)
    first = store.get(investigation_id)
    assert first["state"] == "running"
    store.interrupt_running()
    with manager.store.connect() as db:
        db.execute("UPDATE incidents SET state='closed' WHERE id=?", (incident_id,))
    monkeypatch.setattr(queue, "rank_collected", runner.rank_collected)
    assert collect_pending(service, store, folder, clock) == investigation_id
    after = store.get(investigation_id)
    assert after["state"] == "awaiting_human_review" and after["tool_calls"] == first["tool_calls"]
    assert [event["type"] for event in store.events_after(0, investigation_id)].count("tool_result") == first["tool_calls"]


def test_closed_queued_incident_is_terminal_so_next_work_can_proceed(tmp_path):
    folder = build(tmp_path)
    manager = make_manager(folder)
    incident_id = manager.handle_alarm(alarm("category:apparel")).incident_id
    clock = FakeClock(datetime(2026, 1, 8, 16, 0, tzinfo=UTC))
    store = InvestigationStore(folder / "investigator.db", clock)
    service = IncidentService(manager.store, manager, clock, load_spec())
    enqueue_waiting(service, store)
    with manager.store.connect() as db:
        db.execute("UPDATE incidents SET state='closed' WHERE id=?", (incident_id,))
    assert collect_pending(service, store, folder, clock) is None
    assert store.get(f"INV-{incident_id}")["state"] == "incomplete"
    assert store.next_pending() is None


def test_interrupted_collection_resumes_from_persisted_evidence(tmp_path):
    folder = build(tmp_path)
    manager = make_manager(folder)
    incident_id = manager.handle_alarm(alarm("category:apparel")).incident_id
    clock = FakeClock(datetime(2026, 1, 8, 16, 0, tzinfo=UTC))
    store = InvestigationStore(folder / "investigator.db", clock)
    service = IncidentService(manager.store, manager, clock, load_spec())
    enqueue_waiting(service, store)
    assert store.claim(f"INV-{incident_id}")
    assert store.interrupt_running() == [f"INV-{incident_id}"]
    assert collect_pending(service, store, folder, clock) == f"INV-{incident_id}"
    assert store.get(f"INV-{incident_id}")["state"] == "awaiting_human_review"
