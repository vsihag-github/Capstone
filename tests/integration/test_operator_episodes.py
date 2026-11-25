"""Reset and injection are separate, idempotent public episode handoffs."""

from datetime import UTC, datetime

from incident_fixture import alarm, at, make_manager
from rca.agent.queue import collect_pending, enqueue_waiting, sync_operator_episodes
from rca.agent.store import InvestigationStore
from rca.core.clock import FakeClock
from rca.core.spec import load_spec
from rca.detector.service import IncidentService
from rca.telemetry.changelog import TelemetryDb


def test_reset_closes_existing_and_next_injection_queues_new_work(tmp_path):
    clock = FakeClock(datetime(2026, 1, 1, tzinfo=UTC))
    manager = make_manager(tmp_path)
    service = IncidentService(manager.store, manager, clock, load_spec())
    investigations = InvestigationStore(tmp_path / "investigator.db", clock)
    old = manager.open_injected_episode(1, clock.now())
    assert investigations.start(f"INV-{old}", str(old))
    telemetry = TelemetryDb(tmp_path / "telemetry.db", clock)
    clock.advance(60)
    telemetry.record_episode("reset")
    sync_operator_episodes(service, investigations, tmp_path)
    assert manager.store.get(old)["state"] == "closed"
    assert investigations.get(f"INV-{old}")["state"] == "closed_reset"
    clock.advance(300)
    episode = telemetry.record_episode("inject")
    sync_operator_episodes(service, investigations, tmp_path)
    assert enqueue_waiting(service, investigations) == [f"INV-{old + 1}"]
    assert manager.store.get(old + 1)["state"] == "waiting"
    assert manager.store.get(old + 1)["title"].startswith("Injected episode")
    assert investigations.get(f"INV-{old}")["state"] == "closed_reset"
    assert collect_pending(service, investigations, tmp_path, clock) is None
    assert investigations.get(f"INV-{old + 1}")["state"] == "queued"
    events_before = len(manager.store.events())
    sync_operator_episodes(service, investigations, tmp_path)
    assert len(manager.store.events()) == events_before
    assert enqueue_waiting(service, investigations) == []
    assert episode > 0
    telemetry.close()


def test_alarm_after_injection_attaches_new_episode_not_old_one(tmp_path):
    manager = make_manager(tmp_path)
    prior = manager.handle_alarm(alarm("all", minutes=0)).incident_id
    manager.close_for_reset(2, at(20))
    fresh = manager.open_injected_episode(3, at(25))
    outcome = manager.handle_alarm(alarm("all", minutes=30))
    assert fresh != prior and outcome.incident_id == fresh
    assert manager.store.alarms(prior)[0]["bucket"] == at(0).strftime("%Y-%m-%dT%H:%M:%S")
    assert manager.store.alarms(fresh)[0]["bucket"] == at(30).strftime("%Y-%m-%dT%H:%M:%S")


def test_old_alarms_still_settling_do_not_attach_to_new_episode(tmp_path):
    manager = make_manager(tmp_path)
    fresh = manager.open_injected_episode(1, at(5))
    prior_bucket = manager.handle_alarm(alarm("device:web", minutes=0))
    assert prior_bucket.action == "stale" and prior_bucket.incident_id == fresh
    assert manager.store.alarms(fresh) == []
    assert len(manager.store.incidents()) == 1  # no spurious pre-injection detector incident


def test_queued_episode_reports_missing_baseline_instead_of_no_alarm(tmp_path):
    from rca.detector.engine import MonitorState

    clock = FakeClock(datetime(2026, 1, 8, 12, tzinfo=UTC))
    manager = make_manager(tmp_path)
    service = IncidentService(manager.store, manager, clock, load_spec())
    service.detector = type("DetectorWithoutBaseline", (), {"view": lambda self: {
        "all": MonitorState(status="unknown", detail="no baseline")
    }})()
    investigations = InvestigationStore(tmp_path / "investigator.db", clock)
    incident_id = manager.open_injected_episode(1, clock.now())
    investigation_id = f"INV-{incident_id}"
    investigations.start(investigation_id, str(incident_id))
    clock.advance(45 * 60)
    assert collect_pending(service, investigations, tmp_path, clock) is None
    assert investigations.get(investigation_id)["state"] == "incomplete"
    assert "no usable clean baseline" in investigations.events_after(0, investigation_id)[-1]["payload"]


def test_queued_episode_exits_if_no_alarm_by_deadline(tmp_path):
    clock = FakeClock(datetime(2026, 1, 8, 12, tzinfo=UTC))
    manager = make_manager(tmp_path)
    service = IncidentService(manager.store, manager, clock, load_spec())
    investigations = InvestigationStore(tmp_path / "investigator.db", clock)
    incident_id = manager.open_injected_episode(1, clock.now())
    investigation_id = f"INV-{incident_id}"
    investigations.start(investigation_id, str(incident_id))
    clock.advance(45 * 60)
    assert collect_pending(service, investigations, tmp_path, clock) is None
    assert investigations.get(investigation_id)["state"] == "incomplete"
    assert "detector unavailable" in investigations.events_after(0, investigation_id)[-1]["payload"]
