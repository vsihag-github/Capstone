# EC-A8 (group A, built in step 4): App restart during an incident
# Required behaviour: Detector state is rebuilt from stored buckets; open incidents and the queue are restored;
#   the UI reconnects
from datetime import UTC, datetime, timedelta

from incident_fixture import SPEC, make_loop, serve
from rca.detector.incidents import Report
from telemetry_fixture import START, Fault, copy_of, replace_from

DAY8 = START + timedelta(days=7)


def test_ec_a8(synthetic_history, tmp_path):
    """The program restarts in the middle of an incident: the detector's state is rebuilt from the stored buckets, the open
    incidents and the queue are exactly as they were, and nothing is announced twice. (The UI reconnecting is step 10.)"""
    path = copy_of(synthetic_history, tmp_path / "restart.db")
    replace_from(path, SPEC, DAY8, 1440, seed=12, fault=Fault(start=DAY8 + timedelta(hours=12), cart=0.5))
    before = make_loop(path, tmp_path, datetime(2026, 1, 8, 14, 0, 5, tzinfo=UTC))
    before.tick()
    now = before.clock.now().replace(tzinfo=None)
    area = {"query": "all", "category": "beauty", "device": "all"}
    before.manager.handle_report(
        Report("Neha", area, now - timedelta(minutes=30), "something else", "k", now)
    )  # queued behind it
    client, _ = serve(before.manager, before.clock.now())
    seen = {path: client.get(path).json() for path in ("/api/incidents", "/api/events")}
    in_alarm = {name for name, state in before.detector.view().items() if state.cusum.in_alarm}
    assert in_alarm and len(seen["/api/incidents"]) == 2

    after = make_loop(path, tmp_path, datetime(2026, 1, 8, 14, 0, 35, tzinfo=UTC))  # a new program on the same files
    outcomes = after.tick()
    client, _ = serve(after.manager, after.clock.now())
    assert {o.action for o in outcomes} <= {"duplicate"}  # the replay found the same alarms and recognised each one
    assert {path: client.get(path).json() for path in seen} == seen  # the same incidents, queue and numbered events
    assert {
        name for name, state in after.detector.view().items() if state.cusum.in_alarm
    } == in_alarm  # the detector is as it was
