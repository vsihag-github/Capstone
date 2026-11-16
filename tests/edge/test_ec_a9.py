# EC-A9 (group A, built in step 4 and 8): A slice or funnel stage with too little traffic to test (for example
#   fewer than 30 carts or checkouts in a bucket)
# Required behaviour: Evidence label "insufficient data (n sessions or events)"; outcome inconclusive with that
#   reason; a stage monitor skips that bucket
from datetime import UTC, datetime, timedelta

from incident_fixture import CELLS, MONITORS, SPEC
from rca.detector.engine import OK, UNKNOWN, Detector
from rca.telemetry.reader import open_read_only
from telemetry_fixture import START, copy_of, insert, replace_from, rows

DAY8 = START + timedelta(days=7)
QUIET_FROM = DAY8 + timedelta(hours=12)


def test_ec_a9(synthetic_history, tmp_path):
    """Too little traffic to test (a slice, or a funnel stage with few events in a bucket): the monitor skips that bucket,
    says how little there was, never alarms on it, and is back to normal when the traffic is. (The evidence label and the
    inconclusive outcome are step 8's; this is the detector's side of it.)"""
    path = copy_of(synthetic_history, tmp_path / "quiet.db")
    replace_from(path, SPEC, DAY8, 12 * 60, seed=12)  # normal until noon
    insert(path, rows(SPEC, QUIET_FROM, 30, seed=13, volume=0.02))  # then half an hour at a fiftieth of the traffic
    insert(path, rows(SPEC, QUIET_FROM + timedelta(minutes=30), 690, seed=14))  # then normal again
    detector = Detector(open_read_only(path), SPEC.thresholds, MONITORS, CELLS)
    detector.process(datetime(2026, 1, 8, 12, 25, tzinfo=UTC))  # in the middle of the quiet half hour
    states = detector.view()
    stage, toys = states["stage:checkout_start"], states["category:toys"]
    assert stage.status == UNKNOWN and stage.detail.startswith("insufficient data (") and stage.detail.endswith("events)")
    assert toys.status == UNKNOWN and toys.detail.startswith("insufficient data (") and toys.detail.endswith("sessions)")
    assert stage.last_bucket < QUIET_FROM  # the thin buckets were skipped, not counted as zeros
    assert [d for d in detector.process(datetime(2026, 1, 9, tzinfo=UTC)) if d.alarm] == []  # no alarm from them, before or after
    assert {state.status for state in detector.view().values()} == {OK}
