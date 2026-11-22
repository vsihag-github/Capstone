# EC-A2 (group A, built in step 4): A monitor flaps (alarm, clear, alarm)
# Required behaviour: The same incident stays open until the configured quiet period; no repeated notifications
from incident_fixture import alarm, at, make_manager, states


def test_ec_a2(tmp_path):
    """A monitor flaps before five quiet minutes: one incident, one notice, and closure after the last clear."""
    manager = make_manager(tmp_path)
    first = manager.handle_alarm(alarm("all", minutes=0))  # alerts at 12:10
    assert manager.close_quiet(at(24), states(cleared={"all": 20})) == []  # cleared at 12:20: 4 quiet minutes
    again = manager.handle_alarm(alarm("all", minutes=24))  # it alarms again before the quiet period ends
    assert (again.action, again.incident_id) == ("added", first.incident_id)
    assert manager.close_quiet(at(38), states(cleared={"all": 34})) == []  # second alert at 12:34; 4 quiet minutes
    assert manager.close_quiet(at(39), states(cleared={"all": 34})) == [first.incident_id]  # 5 quiet minutes
    notices = [e for e in manager.store.events() if e["kind"] in ("incident_opened", "slice_added")]
    assert len(notices) == 1 and len(manager.store.incidents()) == 1  # no repeated notification, no second incident
