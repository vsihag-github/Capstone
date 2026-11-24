"""The detector loop on synthetic telemetry (plan step 4, section 6): alarms become incidents, none repeats, quiet ones close."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from incident_fixture import MONITORS, SPEC, make_loop
from rca.core.constants import LIMITS
from rca.detector.loop import INTERVAL_SECONDS, DetectorLoop
from rca.telemetry import reader
from telemetry_fixture import START, Fault, copy_of, replace_from

DAY8 = START + timedelta(days=7)
FAULT_AT = DAY8 + timedelta(hours=12)


def moment(hour: int, minute: int = 0, second: int = 0) -> datetime:
    return datetime(2026, 1, 8, hour, minute, second, tzinfo=UTC)


@pytest.fixture
def clean(synthetic_history):
    return synthetic_history


def faulted(clean, tmp_path, **options) -> object:
    path = copy_of(clean, tmp_path / "faulted.db")
    replace_from(path, SPEC, DAY8, 1440, seed=12, **options)
    return path


def run_until(loop: DetectorLoop, end: datetime, step_minutes: int = 5) -> None:
    while loop.clock.now() < end:
        loop.tick()
        loop.clock.advance(step_minutes * 60)
    loop.tick()


# ----------------------------------------------------------------------------------------------------------- alarms in
def test_a_shop_wide_drop_becomes_one_waiting_incident_listing_every_alarming_slice(clean, tmp_path):
    loop = make_loop(faulted(clean, tmp_path, fault=Fault(start=FAULT_AT, cart=0.5)), tmp_path, moment(12, 10, 5))
    outcomes = loop.tick()
    (incident,) = loop.manager.store.incidents()
    assert [o.action for o in outcomes][0] == "opened" and {o.action for o in outcomes[1:]} == {
        "merged"
    }  # one notice, the rest slices
    assert len(outcomes) >= 2 and len(incident["slices"]) == len(outcomes)  # each alarm is a slice of the one incident
    assert incident["state"] == "waiting" and incident["opened_at"] == "2026-01-08T12:10:00" and incident["metric"] == "kpi"
    onsets = {a["monitor"]: a["estimated_onset"] for a in loop.manager.store.alarms(incident["id"])}
    assert onsets["all"] == "2026-01-08T12:00:00" and {"kind": "monitor", "name": "all"} in incident["slices"]
    assert incident["estimated_onset"] == min(onsets.values()) <= "2026-01-08T12:00:00"  # the plan: the earliest of its alarms


def test_new_episode_rearms_monitor_still_in_alarm_without_reusing_old_buckets(clean, tmp_path):
    telemetry = faulted(clean, tmp_path, fault=Fault(start=FAULT_AT, cart=0.5))
    loop = make_loop(telemetry, tmp_path, moment(12, 10, 5))
    first = loop.tick()[0].incident_id
    assert loop.detector.view()["all"].cusum.in_alarm
    injected_at = moment(12, 25)
    loop.manager.close_for_reset(1, moment(12, 20))
    second = loop.manager.open_injected_episode(2, injected_at.replace(tzinfo=None))
    loop.detector.begin_episode(injected_at)
    run_until(loop, moment(13, 0))
    assert first != second
    assert loop.manager.store.get(first)["state"] == "closed"
    new_alarms = loop.manager.store.alarms(second)
    assert new_alarms and all(alarm["bucket"] >= "2026-01-08T12:25:00" for alarm in new_alarms)


def test_a_second_tick_with_no_new_data_raises_nothing_and_a_long_fault_stays_one_incident(clean, tmp_path):
    loop = make_loop(faulted(clean, tmp_path, fault=Fault(start=FAULT_AT, cart=0.5)), tmp_path, moment(12, 10, 5))
    loop.tick()
    count = len(loop.manager.store.events())
    loop.clock.advance(INTERVAL_SECONDS)
    assert loop.tick() == [] and len(loop.manager.store.events()) == count
    run_until(loop, moment(15, 0))
    assert len(loop.manager.store.incidents()) == 1 and loop.manager.store.incidents()[0]["state"] == "waiting"


def test_a_fault_free_day_makes_no_incident_and_no_event(clean, tmp_path):
    loop = make_loop(clean, tmp_path, moment(6, 0, 5))
    run_until(loop, moment(23, 0))
    assert loop.manager.store.incidents() == [] and loop.manager.store.events() == []


# --------------------------------------------------------------------------------------------------------- restart
def test_after_a_restart_the_incidents_the_queue_and_the_events_are_exactly_as_they_were(clean, tmp_path):
    telemetry = faulted(clean, tmp_path, fault=Fault(start=FAULT_AT, cart=0.5))
    before = make_loop(telemetry, tmp_path, moment(12, 10, 5))
    run_until(before, moment(13, 0))
    incidents, events, queue = before.manager.store.incidents(), before.manager.store.events(), before.manager.queue()
    after = make_loop(telemetry, tmp_path, moment(13, 0, 5))  # the program starts again: new detector, new manager, same files
    outcomes = after.tick()
    assert {o.action for o in outcomes} <= {"duplicate"}  # the 48-hour replay finds the same alarms and recognises each
    assert after.manager.store.incidents() == incidents and after.manager.store.events() == events
    assert after.manager.queue() == queue
    assert after.detector.view()["all"].cusum.in_alarm  # the monitors are back in the state they were in


# ------------------------------------------------------------------------------------------------------------ closing
def test_an_incident_closes_after_the_configured_quiet_period(clean, tmp_path):
    ten_minutes = Fault(start=FAULT_AT, end=FAULT_AT + timedelta(minutes=10), cart=0.5)
    loop = make_loop(faulted(clean, tmp_path, fault=ten_minutes), tmp_path, moment(12, 10, 5))
    run_until(loop, moment(12, 50))
    assert loop.manager.store.incidents()[0]["state"] == "waiting"  # the monitors are still working their way back down
    run_until(loop, moment(18, 0))
    (incident,) = loop.manager.store.incidents()
    cleared = max(s.cleared_at for s in loop.detector.view().values() if s.cleared_at)
    expected_close = (cleared + timedelta(minutes=LIMITS.close_after_quiet_minutes)).strftime("%Y-%m-%dT%H:%M:%S")
    assert incident["state"] == "closed" and incident["closed_at"] == expected_close
    assert [e["kind"] for e in loop.manager.store.events(incident["id"])][-1] == "closed"


# ------------------------------------------------------------------------------------------------------------ data gaps
def test_a_data_gap_is_noted_once_for_each_monitor_when_it_starts_and_once_when_it_ends(clean, tmp_path):
    gap = (datetime(2026, 1, 8, 10, 0), datetime(2026, 1, 8, 10, 20))  # four of twelve buckets: more than a fifth of the hour
    loop = make_loop(faulted(clean, tmp_path, gaps=[gap]), tmp_path, moment(9, 30, 5))
    run_until(loop, moment(12, 0))
    events = loop.manager.store.events()
    kinds = [e["kind"] for e in events]
    assert kinds.count("monitor_suppressed") == kinds.count("monitor_resumed") == len(MONITORS)
    assert {e["detail"]["monitor"] for e in events if e["kind"] == "monitor_suppressed"} == {m.name for m in MONITORS}
    assert loop.manager.store.incidents() == []  # a gap is not a collapse


def test_the_start_up_replay_does_not_announce_a_gap_that_was_already_over(clean, tmp_path):
    gap = (datetime(2026, 1, 8, 10, 0), datetime(2026, 1, 8, 10, 20))
    loop = make_loop(faulted(clean, tmp_path, gaps=[gap]), tmp_path, moment(13, 0, 5))  # started after it was all over
    loop.tick()
    assert loop.manager.store.events() == []


# ---------------------------------------------------------------------------------------------------------- the loop
async def test_run_ticks_straight_away_and_then_every_thirty_seconds_of_clock_time(clean, tmp_path):
    loop = make_loop(clean, tmp_path, moment(6, 0, 5))
    times = []
    loop.tick = lambda: times.append(loop.clock.now())
    task = asyncio.create_task(loop.run())
    await loop.clock.advance_settled(0)
    await loop.clock.advance_settled(95)
    task.cancel()
    assert times == [moment(6, 0, 5) + timedelta(seconds=INTERVAL_SECONDS * n) for n in range(4)]  # at 0, 30, 60 and 90 seconds
    assert INTERVAL_SECONDS == 30


# -------------------------------------------------------------------------------------- the timeline of one alert (section 4)
def test_the_trigger_bucket_alerts_the_second_it_becomes_final_five_minutes_after_it_closes(clean, tmp_path):
    """Bucket k is 12:00 to 12:05. It closes at E = 12:05 and settles five minutes later: T_alert = E + 5 = 12:10:00."""
    loop = make_loop(faulted(clean, tmp_path, fault=Fault(start=FAULT_AT, cart=0.5)), tmp_path, moment(12, 9, 59))
    assert loop.tick() == [] and loop.manager.store.incidents() == []  # one second early: the bucket can still change
    loop.clock.advance(1)
    assert loop.tick() and len(loop.manager.store.incidents()) == 1
    incident = loop.manager.store.incidents()[0]
    assert incident["trigger_bucket"] == "2026-01-08T12:00:00" and incident["alert_time"] == "2026-01-08T12:10:00"


def test_the_bucket_after_the_trigger_bucket_is_final_five_minutes_after_the_alert_and_not_before(clean, tmp_path):
    """Bucket k+1 (12:05 to 12:10) is what the re-test reads. It closed at the alert, so it settles at T_alert + 5 = 12:15:00."""
    loop = make_loop(faulted(clean, tmp_path, fault=Fault(start=FAULT_AT, cart=0.5)), tmp_path, moment(12, 10, 0))
    loop.tick()
    shop = loop.detector.view()["all"]
    assert shop.last_bucket == datetime(2026, 1, 8, 12, 0)  # the trigger bucket, and no further
    loop.clock.advance(4 * 60 + 59)  # 12:14:59
    loop.tick()
    assert shop.last_bucket == datetime(2026, 1, 8, 12, 0)  # k+1 can still change
    loop.clock.advance(1)  # 12:15:00
    loop.tick()
    assert shop.last_bucket == datetime(2026, 1, 8, 12, 5)


def test_the_detector_has_no_idea_of_final_of_its_own_so_when_the_shared_definition_changes_its_timing_follows(
    clean, tmp_path, monkeypatch
):
    """If settling took ten minutes instead of five, the trigger bucket (12:00 to 12:05) would alert at 12:15, not 12:10."""
    monkeypatch.setattr(
        reader, "settling_minutes", lambda window, session_attributed=True: 2 * window if session_attributed else 0
    )
    loop = make_loop(faulted(clean, tmp_path, fault=Fault(start=FAULT_AT, cart=0.5)), tmp_path, moment(12, 14, 59))
    assert loop.tick() == [] and loop.manager.store.incidents() == []  # the old rule would have alerted by now
    loop.clock.advance(1)
    assert loop.tick() and loop.manager.store.incidents()[0]["alert_time"] == "2026-01-08T12:15:00"
