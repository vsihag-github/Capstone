"""Grouping alarms into incidents (plan step 4, section 6): each rule, in the order the plan gives them."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from incident_fixture import alarm, at, make_manager, states
from rca.detector.incidents import IncidentManager, Report
from rca.detector.store import moment


@pytest.fixture
def manager(tmp_path) -> IncidentManager:
    return make_manager(tmp_path)


def kinds(manager, incident_id=None) -> list[str]:
    return [event["kind"] for event in manager.store.events(incident_id)]


# ------------------------------------------------------------------------------------------------- a new incident
def test_the_first_alarm_opens_a_waiting_incident_with_everything_the_plan_lists(manager):
    outcome = manager.handle_alarm(alarm("all", minutes=0, onset=-5))
    incident = manager.store.get(outcome.incident_id)
    assert outcome.action == "opened" and incident["state"] == "waiting" and incident["source"] == "detector"
    assert incident["opened_at"] == "2026-01-08T12:10:00" and incident["alert_time"] == "2026-01-08T12:10:00"
    assert incident["estimated_onset"] == "2026-01-08T11:55:00" and incident["trigger_bucket"] == "2026-01-08T12:00:00"
    assert (
        incident["metric"] == "kpi"
        and incident["metrics"] == ["kpi"]
        and incident["slices"] == [{"kind": "monitor", "name": "all"}]
    )
    assert incident["related_to"] is None and incident["closed_at"] is None and "the whole shop" in incident["title"]
    (alarm_row,) = manager.store.alarms(incident["id"])
    assert (alarm_row["monitor"], alarm_row["bucket"]) == ("all", "2026-01-08T12:00:00")
    assert kinds(manager) == ["incident_opened"]


def test_a_stage_alarm_records_its_own_metric(manager):
    incident = manager.store.get(manager.handle_alarm(alarm("stage:checkout_completion")).incident_id)
    assert incident["metric"] == "checkout_completion" and "Checkout completion" in incident["title"]


# ------------------------------------------------------------------------------------------------------- rule 1
def test_an_alarm_on_a_monitor_the_incident_already_has_is_added_quietly(manager):
    first = manager.handle_alarm(alarm("category:apparel", minutes=0))
    again = manager.handle_alarm(alarm("category:apparel", minutes=40))  # a flap, long after the 15-minute window
    assert (again.action, again.incident_id) == ("added", first.incident_id)
    assert len(manager.store.incidents()) == 1 and len(manager.store.alarms(first.incident_id)) == 2
    assert kinds(manager) == ["incident_opened", "alarm_added"]  # no second notice, no new slice


# ------------------------------------------------------------------------------------------------------- rule 2
def test_an_alarm_on_another_monitor_within_fifteen_minutes_merges_and_says_which_slice_was_added(manager):
    first = manager.handle_alarm(alarm("all", minutes=0, onset=-5))
    merged = manager.handle_alarm(alarm("category:apparel", minutes=10, onset=-20))
    assert (merged.action, merged.incident_id) == ("merged", first.incident_id)
    incident = manager.store.get(first.incident_id)
    assert [s["name"] for s in incident["slices"]] == ["all", "category:apparel"]
    assert incident["estimated_onset"] == "2026-01-08T11:40:00"  # the earliest of its alarms
    event = manager.store.events(first.incident_id)[-1]
    assert event["kind"] == "slice_added" and event["detail"]["slice"] == "category apparel"
    assert event["detail"]["why"] == "within 15 minutes"


def test_a_merge_notes_every_metric_that_alarmed_even_across_metrics(manager):
    first = manager.handle_alarm(alarm("all"))
    manager.handle_alarm(alarm("stage:checkout_completion", minutes=5))
    assert manager.store.get(first.incident_id)["metrics"] == ["kpi", "checkout_completion"]


def test_an_alarm_after_the_merge_window_is_a_new_incident_and_it_queues_behind_the_first(manager):
    first = manager.handle_alarm(alarm("device:web", minutes=0))
    second = manager.handle_alarm(alarm("category:toys", minutes=30))  # twenty minutes after the first one's last alarm
    assert second.action == "opened" and second.incident_id != first.incident_id
    assert [(i["id"], i["position"]) for i in manager.queue()] == [(first.incident_id, 1), (second.incident_id, 2)]


def test_a_slow_small_slice_inside_the_area_already_alarming_joins_however_late_it_alarms(manager):
    """Toys needs more evidence than the whole shop: it alarms 20 to 40 minutes after the rest of a shop-wide fall (amendment)."""
    first = manager.handle_alarm(alarm("all", minutes=0))
    late = manager.handle_alarm(alarm("category:toys", minutes=60))  # an hour later, far outside the 15 minutes
    assert (late.action, late.incident_id) == ("merged", first.incident_id) and len(manager.store.incidents()) == 1
    assert manager.store.events(first.incident_id)[-1]["detail"]["why"] == "inside the area already alarming"


def test_a_slice_the_incident_does_not_already_cover_still_waits_for_the_fifteen_minute_rule(manager):
    first = manager.handle_alarm(alarm("device:web", minutes=0))
    toys = manager.handle_alarm(alarm("category:toys", minutes=60))  # toys also sells on ios and android: web does not contain it
    assert toys.action == "opened" and toys.incident_id != first.incident_id
    wider = manager.handle_alarm(alarm("all", minutes=120))  # and a wider slice is not inside a narrower one either
    assert wider.action == "opened" and len(manager.store.incidents()) == 3


def test_an_incident_that_has_closed_no_longer_covers_anything(manager):
    first = manager.handle_alarm(alarm("all", minutes=0))
    manager.close_quiet(at(60), states(cleared={"all": 20}))
    assert manager.handle_alarm(alarm("category:toys", minutes=100)).incident_id != first.incident_id


def test_the_window_runs_from_the_last_alarm_so_a_slow_storm_keeps_extending_it(manager):
    first = manager.handle_alarm(alarm("all", minutes=0))
    for step, monitor in enumerate(("device:web", "device:ios", "device:android", "category:home"), start=1):
        assert (
            manager.handle_alarm(alarm(monitor, minutes=12 * step)).incident_id == first.incident_id
        )  # each within 15 of the last
    assert len(manager.store.incidents()) == 1


def test_a_running_investigation_is_not_restarted_and_what_came_after_it_began_is_in_the_numbered_events(manager):
    first = manager.handle_alarm(alarm("all"))
    with manager.store.connect() as db:
        db.execute("UPDATE incidents SET state = 'investigating' WHERE id = ?", (first.incident_id,))
        began = manager.store.log(db, at(11), "investigation_started", first.incident_id)
    merged = manager.handle_alarm(alarm("category:home", minutes=8))
    assert merged.action == "merged" and manager.store.get(first.incident_id)["state"] == "investigating"
    later = manager.store.events(first.incident_id, after=began)
    assert [e["kind"] for e in later] == ["slice_added"]  # the report can say "added after the investigation started"


def test_the_screen_collapses_a_long_list_of_slices_beyond_six(manager):
    names = (
        "all",
        "device:web",
        "device:ios",
        "device:android",
        "category:home",
        "category:apparel",
        "category:toys",
        "query:head",
    )
    for minutes, name in enumerate(names):
        manager.handle_alarm(alarm(name, minutes=minutes))
    incident = manager.store.incidents()[0]
    assert len(manager.store.incidents()) == 1 and manager.summarise_slices(incident) == {
        "shown": list(names[:6]),
        "hidden": 2,
        "total": 8,
    }  # the model sees all eight; the screen shows six and "2 more"


# ------------------------------------------------------------------------------------------------------- rule 3
def test_an_alarm_on_a_monitor_of_an_incident_that_closed_within_two_hours_is_a_new_incident_related_to_it(manager):
    first = manager.handle_alarm(alarm("all", minutes=0))
    assert manager.close_quiet(at(60), states(cleared={"all": 20})) == [first.incident_id]  # 40 quiet minutes: it closed at 12:25
    again = manager.handle_alarm(alarm("all", minutes=100))  # seventy-five minutes after it closed
    assert again.action == "opened" and again.related_to == first.incident_id
    assert manager.store.get(again.incident_id)["related_to"] == first.incident_id
    assert manager.store.events(again.incident_id)[0]["detail"]["related_to"] == first.incident_id


def test_it_is_not_related_after_two_hours_or_by_a_different_monitor(manager):
    first = manager.handle_alarm(alarm("all", minutes=0))
    manager.close_quiet(at(60), states(cleared={"all": 20}))  # closed at 12:25
    other = manager.handle_alarm(alarm("device:web", minutes=80))  # a different monitor, an hour after
    late = manager.handle_alarm(alarm("all", minutes=300))  # the same monitor, long after
    assert other.related_to is None and late.related_to is None
    assert first.incident_id not in {
        manager.store.get(other.incident_id)["related_to"],
        manager.store.get(late.incident_id)["related_to"],
    }


# ------------------------------------------------------------------------------------------------------- closing
def test_an_incident_closes_after_five_quiet_minutes(manager):
    first = manager.handle_alarm(alarm("all", minutes=0))
    assert manager.close_quiet(at(24), states(cleared={"all": 20})) == []  # 4 minutes since it cleared at 12:20
    assert manager.close_quiet(at(25), states(cleared={"all": 20})) == [first.incident_id]  # 5 minutes
    incident = manager.store.get(first.incident_id)
    assert incident["state"] == "closed" and incident["closed_at"] == "2026-01-08T12:25:00"
    assert kinds(manager)[-1] == "closed"


def test_manual_close_is_selected_audited_and_requires_fresh_activity(manager):
    first = manager.handle_alarm(alarm("device:web", minutes=0))
    second = manager.handle_alarm(alarm("category:toys", minutes=60))
    old_activity = manager.store.get(first.incident_id)["last_activity"]
    event_id = manager.store.events(first.incident_id)[-1]["id"]
    with pytest.raises(ValueError, match="activity changed"):
        manager.close_selected(first.incident_id, at(100), "demo is finished", "outdated", event_id)
    with pytest.raises(ValueError, match="activity changed"):
        manager.close_selected(first.incident_id, at(100), "demo is finished", old_activity, event_id - 1)
    assert manager.store.get(first.incident_id)["state"] == "waiting"
    closed = manager.close_selected(first.incident_id, at(100), "demo is finished", old_activity, event_id)
    assert closed["state"] == "closed" and closed["closed_at"] == "2026-01-08T13:40:00"
    assert manager.store.get(second.incident_id)["state"] == "waiting"
    assert manager.store.events(first.incident_id)[-1]["kind"] == "manually_closed"
    assert manager.store.events(first.incident_id)[-1]["detail"] == {"reason": "demo is finished"}
    with pytest.raises(ValueError, match="closed"):
        manager.close_selected(first.incident_id, at(101), "repeat", old_activity, event_id)
    assert manager.close_selected(999, at(101), "unknown", old_activity, event_id) is None


def test_a_monitor_still_in_alarm_keeps_its_incident_open_however_long(manager):
    manager.handle_alarm(alarm("all", minutes=0))
    assert manager.close_quiet(at(600), states(in_alarm=("all",))) == []


def test_one_monitor_in_alarm_keeps_the_whole_incident_open(manager):
    manager.handle_alarm(alarm("all", minutes=0))
    manager.handle_alarm(alarm("category:home", minutes=5))
    assert manager.close_quiet(at(200), states(in_alarm=("category:home",), cleared={"all": 20})) == []


def test_a_flapping_monitor_does_not_close_its_incident_between_flaps(manager):
    first = manager.handle_alarm(alarm("all", minutes=0))
    assert manager.close_quiet(at(19), states(cleared={"all": 15})) == []  # cleared 4 minutes ago: not 5 yet
    assert manager.handle_alarm(alarm("all", minutes=19)).incident_id == first.incident_id  # it alarms again: the same incident
    assert len(manager.store.incidents()) == 1


def test_an_investigation_in_progress_is_not_closed_under_it(manager):
    first = manager.handle_alarm(alarm("all", minutes=0))
    with manager.store.connect() as db:
        db.execute("UPDATE incidents SET state = 'investigating' WHERE id = ?", (first.incident_id,))
    assert manager.close_quiet(at(300), states(cleared={"all": 20})) == []


# ------------------------------------------------------------------------------------------- replay, windows, the log
def test_an_alarm_already_recorded_is_recognised_and_nothing_is_repeated(manager):
    detection = alarm("all", minutes=0)
    first = manager.handle_alarm(detection)
    count = len(manager.store.events())
    again = manager.handle_alarm(detection)  # what a replay after a restart does
    assert (again.action, again.incident_id) == ("duplicate", first.incident_id)
    assert len(manager.store.events()) == count and len(manager.store.alarms(first.incident_id)) == 1


def test_the_incident_window_runs_from_onset_to_one_quiet_period_after_it_closed(manager):
    first = manager.handle_alarm(alarm("all", minutes=0, onset=-5))  # onset 11:55
    assert manager.excluded(at(-5), at(0)) and manager.excluded(at(200), at(205))  # open: no end
    manager.close_quiet(at(60), states(cleared={"all": 20}))  # closed at 12:25 -> its window ends at 12:30
    assert manager.excluded(at(29), at(30)) and not manager.excluded(at(30), at(35)) and not manager.excluded(at(-30), at(-10))
    assert first.incident_id == 1


def test_the_event_log_is_numbered_and_the_database_refuses_to_change_or_delete_it(manager):
    manager.handle_alarm(alarm("all"))
    manager.handle_alarm(alarm("device:web", minutes=5))
    numbers = [e["id"] for e in manager.store.events()]
    assert numbers == sorted(numbers) and len(set(numbers)) == len(numbers) >= 2
    with manager.store.connect() as db, pytest.raises(sqlite3.DatabaseError, match="append-only"):
        db.execute("UPDATE events SET kind = 'forged'")
    with manager.store.connect() as db, pytest.raises(sqlite3.DatabaseError, match="append-only"):
        db.execute("DELETE FROM events")


def test_incidents_and_the_queue_survive_a_restart_of_the_program(tmp_path):
    before = make_manager(tmp_path)
    a, b = before.handle_alarm(alarm("device:web", minutes=0)), before.handle_alarm(alarm("category:toys", minutes=40))
    after = make_manager(tmp_path)  # the same file, a new manager: what a restart does
    assert [i["id"] for i in after.store.incidents()] == [a.incident_id, b.incident_id]
    assert [(i["id"], i["position"]) for i in after.queue()] == [(a.incident_id, 1), (b.incident_id, 2)]
    assert after.store.events() == before.store.events()


# ------------------------------------------------------------------------------------------------------ human reports
def report(manager, name="Neha", category="all", device="all", query="all", started=-10, received=0, key="k1") -> Report:
    area = {"query": query, "category": category, "device": device}
    return Report(name, area, at(started), "fewer add-to-carts", key, at(received))


def test_a_report_overlapping_a_recent_incident_joins_it_as_reported_by_name(manager):
    first = manager.handle_alarm(alarm("category:apparel", minutes=0))  # active until 12:10
    joined = manager.handle_report(report(manager, category="apparel", device="android", received=15))
    assert (joined.action, joined.incident_id) == ("joined", first.incident_id)
    assert manager.store.events(first.incident_id)[-1]["kind"] == "report_joined"
    assert manager.store.events(first.incident_id)[-1]["detail"]["reporter"] == "Neha"
    assert len(manager.store.incidents()) == 1 and manager.store.reports(first.incident_id)[0]["reporter_name"] == "Neha"


def test_a_report_for_a_different_area_does_not_join_even_inside_the_window(manager):
    first = manager.handle_alarm(alarm("category:apparel", minutes=0))
    other = manager.handle_report(report(manager, category="toys", received=12))
    assert other.action == "opened" and other.incident_id != first.incident_id
    assert manager.store.get(other.incident_id)["source"] == "human"


def test_a_report_for_the_whole_shop_overlaps_any_incident(manager):
    first = manager.handle_alarm(alarm("category:toys", minutes=0))
    assert manager.handle_report(report(manager, received=12)).incident_id == first.incident_id


def test_a_report_outside_the_window_opens_its_own_human_incident(manager):
    manager.handle_alarm(alarm("all", minutes=0))
    new = manager.handle_report(report(manager, category="home", started=-30, received=40))
    incident = manager.store.get(new.incident_id)
    assert new.action == "opened" and incident["source"] == "human" and incident["reporter_name"] == "Neha"
    assert incident["state"] == "waiting" and incident["estimated_onset"] == "2026-01-08T11:30:00"  # the time the reporter gave
    assert incident["slices"][0]["category"] == "home" and kinds(manager)[-1] == "report_received"


def test_the_same_key_gives_the_same_incident_even_when_the_report_had_joined_another(manager):
    first = manager.handle_alarm(alarm("all", minutes=0))
    one = manager.handle_report(report(manager, key="abc", received=12))
    two = manager.handle_report(report(manager, key="abc", received=13))
    assert one.action == "joined" and (two.action, two.incident_id) == ("duplicate", first.incident_id)
    assert len(manager.store.reports(first.incident_id)) == 1


def test_a_report_that_arrives_with_no_alarm_at_all_is_queued_and_becomes_a_human_incident(manager):
    outcome = manager.handle_report(report(manager, category="beauty", device="ios", key="solo"))
    assert outcome.action == "opened" and [i["id"] for i in manager.queue()] == [outcome.incident_id]


def test_a_report_is_stored_as_context_never_as_an_alarm(manager):
    outcome = manager.handle_report(report(manager, category="beauty", key="ctx"))
    assert manager.store.alarms(outcome.incident_id) == []  # a report is never evidence the detector acted on
    assert moment(manager.store.reports(outcome.incident_id)[0]["started_at"]) == at(-10)


# ------------------------------------------------------------------------------------------------------ at the same moment
def test_reports_and_alarms_arriving_together_on_several_threads_are_grouped_as_if_one_at_a_time(tmp_path):
    """Each worker has its own manager and connections on the one file. Without the write lock taken before the grouping decision,
    two reports for one area could each find "no incident" and each open one."""
    workers = [make_manager(tmp_path) for _ in range(8)]

    def submit(number: int):
        manager = workers[number % 8]
        area = {"query": "all", "category": "toys", "device": "ios"}
        return manager.handle_report(Report("Neha", area, at(-10), "fewer add-to-carts", f"key-{number}", at(0)))

    with ThreadPoolExecutor(8) as pool:
        outcomes = list(pool.map(submit, range(24)))
    store = workers[0].store
    assert sorted(o.action for o in outcomes) == ["joined"] * 23 + ["opened"]
    (incident,) = store.incidents()
    assert len(store.reports(incident["id"])) == 24

    detection = alarm("all", minutes=0)
    with ThreadPoolExecutor(8) as pool:
        replies = list(pool.map(lambda number: workers[number % 8].handle_alarm(detection), range(16)))
    assert [r.action for r in replies].count("duplicate") == 15 and len(store.alarms(replies[0].incident_id)) == 1
