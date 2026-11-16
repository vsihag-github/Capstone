"""The detector on the REAL simulator with REAL faults (plan step 4, "done when"; section 4, the timeline of one alert).

Twelve fault-free days of real simulated history, then the shop simulated on with an incident injected through the real operator.
The detector, the incident store and the loop are the real ones too; only the clock is fake.
"""

from datetime import datetime, timedelta

import pytest

from incident_fixture import make_loop
from live_fault import Continuation, bucket_z
from rca.core.clock import FakeClock

T0 = datetime(2026, 1, 1)  # the end of the shared history: where the simulation goes on from
HOURS = 3
FAULT_AT = T0 + timedelta(hours=1)
BUCKET = timedelta(minutes=5)


@pytest.fixture(scope="module")
def lab(real_history_folder):
    return Continuation(real_history_folder)


def watch(lab, tmp_path, label, minutes_in=60, seed=1):
    """The loop, after one tick at the end of the run, over the telemetry of `label` injected `minutes_in` minutes after T0."""
    telemetry = lab.run(tmp_path, T0, label, minutes_in, HOURS, seed)
    loop = make_loop(telemetry, tmp_path, FakeClock().now() + timedelta(hours=HOURS))
    loop.tick()
    return loop


def alarms_of(loop, incident) -> dict[str, dict]:
    return {a["monitor"]: a for a in loop.manager.store.alarms(incident["id"])}


def minutes_after(moment: str, since: datetime) -> float:
    return (datetime.fromisoformat(moment) - since).total_seconds() / 60


# ------------------------------------------------------------------------------------------------ a whole-shop drop
def test_a_drop_of_about_half_the_kpi_for_the_whole_shop_becomes_an_incident_in_about_ten_minutes(lab, tmp_path):
    loop = watch(lab, tmp_path, "CL-05")  # a search deployment that slows every request: the KPI falls about 50%
    (incident,) = loop.manager.store.incidents()  # and nothing before it
    alarms = alarms_of(loop, incident)
    assert "all" in alarms and 5 <= minutes_after(incident["opened_at"], FAULT_AT) <= 20
    assert minutes_after(alarms["all"]["alarm_time"], FAULT_AT) == pytest.approx(10, abs=5)  # the plan: about ten minutes
    assert incident["state"] == "waiting" and incident["metric"] == "kpi"
    assert minutes_after(incident["estimated_onset"], FAULT_AT) <= 5  # the dip is not dated after it began


# ------------------------------------------------------------------------------------------- a drop confined to apparel
def test_a_drop_confined_to_apparel_is_found_by_the_apparel_monitor_and_the_other_categories_stay_quiet(lab, tmp_path):
    loop = watch(lab, tmp_path, "CL-02")  # a feed failure that leaves apparel items unavailable
    (incident,) = loop.manager.store.incidents()
    alarms = alarms_of(loop, incident)
    assert "category:apparel" in alarms and minutes_after(alarms["category:apparel"]["alarm_time"], FAULT_AT) <= 35
    assert not {m for m in alarms if m.startswith("category:")} - {
        "category:apparel"
    }  # beauty, electronics, home and toys saw nothing
    assert all(minutes_after(a["alarm_time"], FAULT_AT) >= 0 for a in alarms.values())  # no alarm before the fault


# --------------------------------------------------------------------------------------------- CL-10, the transient dip
@pytest.mark.parametrize("minutes_in", [0, 1, 2, 3, 4])
def test_cl10_alerts_after_the_dip_is_over_and_the_next_bucket_is_clean_wherever_in_the_bucket_it_was_pressed(
    lab, tmp_path, minutes_in
):
    """The demo case "alert, then no confirmed drop": the dip must be over by the end of the trigger bucket, or the re-test (which
    reads the buckets after it) would find the dip still there. The fault begins on the next bucket boundary, whatever moment the
    presenter pressed the button."""
    duration = lab.spec.checklist.incident[9].faults[0].duration_minutes
    started = (
        FAULT_AT if minutes_in == 0 else FAULT_AT + BUCKET
    )  # the operator waits for the boundary (the next one if mid-bucket)
    loop = watch(lab, tmp_path, "CL-10", 60 + minutes_in, seed=minutes_in + 1)
    (incident,) = loop.manager.store.incidents()
    trigger = datetime.fromisoformat(alarms_of(loop, incident)["all"]["bucket"])
    assert minutes_after(incident["alert_time"], started) >= duration  # the alert comes after the dip has ended
    assert minutes_after(incident["alert_time"], started) <= duration + 10
    assert bucket_z(loop.detector, "all", trigger) > 3  # the trigger bucket is the dip ...
    # ... and the next one, which the re-test reads, is normal. A normal bucket scores about N(0, 1) (20 seeds: mean -0.04,
    # sd 0.95), one still in the dip about 6, so 3.5 tells them apart; 1.65 would fail one seed in 20 by chance.
    assert bucket_z(loop.detector, "all", trigger + BUCKET) < 3.5


def test_cl10_is_one_bucket_not_two_which_is_why_the_alert_comes_after_the_dip(lab):
    """Measured on the real simulator: a ten-minute dip alerts on its first bucket and the second is still inside it."""
    fault = lab.spec.checklist.incident[9].faults[0]
    assert fault.duration_minutes <= 5 and fault.align_to_bucket
    assert fault.knobs["slowdown_factor"] > 3  # strong enough that one bucket is enough to alert: that is why it must be one
