# EC-A2 (group A, built in step 4): A monitor flaps (alarm, clear, alarm)
# Required behaviour: The same incident stays open until 30 quiet minutes; no repeated notifications
from incident_fixture import alarm, at, make_manager, states


def test_ec_a2(tmp_path):
    """A monitor alarms, clears, alarms again: still one incident, one notice, and it closes only after 30 quiet minutes."""
    manager = make_manager(tmp_path)
    first = manager.handle_alarm(alarm("all", minutes=0))  # alerts at 12:10
    assert manager.close_quiet(at(35), states(cleared={"all": 20})) == []  # cleared at 12:20: 15 quiet minutes, not 30
    again = manager.handle_alarm(alarm("all", minutes=35))  # it alarms again at 12:45
    assert (again.action, again.incident_id) == ("added", first.incident_id)
    assert manager.close_quiet(at(60), states(cleared={"all": 45})) == []  # cleared again at 12:45: 15 quiet minutes
    assert manager.close_quiet(at(75), states(cleared={"all": 45})) == [first.incident_id]  # 30 quiet minutes after the last time
    notices = [e for e in manager.store.events() if e["kind"] in ("incident_opened", "slice_added")]
    assert len(notices) == 1 and len(manager.store.incidents()) == 1  # no repeated notification, no second incident
