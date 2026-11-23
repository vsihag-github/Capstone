"""A queued detector incident is investigated once by the rule-based collector and finishes with a checked report."""

import contextlib
import json
from datetime import UTC, datetime

from incident_fixture import alarm, make_manager
from rca.agent.queue import collect_pending, enqueue_waiting
from rca.agent.store import InvestigationStore
from rca.core.clock import FakeClock
from rca.core.spec import load_spec
from rca.detector.service import IncidentService
from tools_fixture import build


def test_worker_investigates_queued_incident_and_stores_a_report(tmp_path):
    folder = build(tmp_path)
    manager = make_manager(folder)
    incident_id = manager.handle_alarm(alarm("category:apparel")).incident_id
    clock = FakeClock(datetime(2026, 1, 8, 16, 0, tzinfo=UTC))
    store = InvestigationStore(folder / "investigator.db", clock)
    service = IncidentService(manager.store, manager, clock, load_spec())
    assert enqueue_waiting(service, store) == [f"INV-{incident_id}"]
    assert collect_pending(service, store, folder, clock) == f"INV-{incident_id}"
    result = store.get(f"INV-{incident_id}")
    assert result["state"] == "completed" and result["outcome"] and json.loads(result["report"])["validated"] is True
    assert (folder / "replays" / f"INV-{incident_id}.json").is_file()  # a recording for the Replay page
    records = store.evidence_for(f"INV-{incident_id}")
    assert result["tool_calls"] == len(records) > 0
    assert all("arguments are not valid" not in json.loads(item["record"])["reason"] for item in records)
    assert json.loads(result["checkpoint"])["steps"] == ["checks"]
    assert collect_pending(service, store, folder, clock) is None
    assert enqueue_waiting(service, store) == []
    assert store.events_after(0, f"INV-{incident_id}")[-1]["type"] == "investigation_completed"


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
    assert store.get(f"INV-{incident_id}")["state"] == "completed"


def test_demo_mode_does_not_stop_investigations_but_the_collect_switch_does(tmp_path, monkeypatch):
    """RCA_DEMO_MODE only opens the operator routes; `collect_enabled=False` (RCA_COLLECT_INVESTIGATIONS=0) is the off switch."""
    import asyncio

    from rca.agent.queue import watch_queue
    from rca.core.config import Settings

    assert Settings.from_env({"RCA_DEMO_MODE": "1"}).collect_investigations is True
    assert Settings.from_env({"RCA_DEMO_MODE": "1", "RCA_COLLECT_INVESTIGATIONS": "0"}).collect_investigations is False

    class Stop(Exception):
        pass

    for enabled in (True, False):
        folder = tmp_path / str(enabled)
        folder.mkdir()
        build(folder)
        manager = make_manager(folder)
        incident_id = manager.handle_alarm(alarm("category:apparel")).incident_id
        clock = FakeClock(datetime(2026, 1, 8, 16, 0, tzinfo=UTC))
        store = InvestigationStore(folder / "investigator.db", clock)
        service = IncidentService(manager.store, manager, clock, load_spec())

        async def stop(_seconds, *, _clock=clock):
            raise Stop

        monkeypatch.setattr(clock, "sleep", stop)
        with contextlib.suppress(Stop):
            asyncio.run(watch_queue(service, store, clock, folder, collect_enabled=enabled))
        assert store.get(f"INV-{incident_id}")["state"] == ("completed" if enabled else "queued")
