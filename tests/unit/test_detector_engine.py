"""The detector engine on synthetic telemetry (plan step 4, sections 1, 2 and 6): what it alarms on, and what it does not."""

from datetime import UTC, datetime, timedelta

import pytest

from rca.core.spec import load_spec
from rca.detector.baseline import Baselines
from rca.detector.engine import ALARM, LEARNING, OK, SUPPRESSED, UNKNOWN, Detector
from rca.detector.monitors import build_monitors
from rca.telemetry.reader import open_read_only
from telemetry_fixture import START, Fault, copy_of, make_history, replace_from

SPEC = load_spec()
MONITORS = build_monitors(SPEC.thresholds)
DAY8 = START + timedelta(days=7)  # the first day with a full week of history behind it
FAULT_AT = DAY8 + timedelta(hours=12)
END = datetime(2026, 1, 9, tzinfo=UTC)  # the data ends here


def at(hour: int, minute: int = 0) -> datetime:
    """A moment on the eighth day, naive UTC like the tables and the alerts."""
    return datetime(2026, 1, 8, hour, minute)


def now(hour: int, minute: int = 0) -> datetime:
    """The same moment as the clock gives it: aware."""
    return at(hour, minute).replace(tzinfo=UTC)


@pytest.fixture
def clean(synthetic_history):
    """Eight fault-free days (see conftest)."""
    return synthetic_history


def engine(path, excluded=lambda start, end: False) -> Detector:
    return Detector(open_read_only(path), SPEC.thresholds, MONITORS, SPEC.shop.cells(), excluded)


def with_fault(clean, tmp_path, **fault) -> Detector:
    path = copy_of(clean, tmp_path / "faulted.db")
    replace_from(path, SPEC, DAY8, 1440, seed=12, fault=Fault(start=FAULT_AT, **fault))
    return engine(path)


def alarmed(detections) -> dict:
    """monitor -> the first alarm it raised."""
    first = {}
    for detection in detections:
        if detection.alarm and detection.monitor not in first:
            first[detection.monitor] = detection
    return first


# ------------------------------------------------------------------------------------------------------------ fault-free
def test_baseline_falls_back_to_older_clean_week_when_recent_incidents_exclude_all_days(clean):
    # Recent clean history is exhausted, but older same-hour data still exists.
    db = open_read_only(clean)
    hour = at(12)
    def excluded(start, end):
        return start >= hour - timedelta(days=2)
    baselines = Baselines(db, MONITORS, SPEC.shop.cells(), SPEC.thresholds.gap_rules.min_minutes_present,
                          excluded, history_days=2)
    assert baselines._compute(hour, range(1, 3))["all"] is None
    assert all(rate is not None for rate in baselines.rates_at(hour).values())
    db.close()


def test_a_fault_free_day_raises_no_alarm_and_every_monitor_is_ok(clean):
    detector = engine(clean)
    assert [d for d in detector.process(END) if d.alarm] == []
    assert {state.status for state in detector.view().values()} == {OK}


# ------------------------------------------------------------------------------------------------------------ detection
def test_a_whole_shop_halving_of_the_kpi_alarms_within_about_ten_minutes(clean, tmp_path):
    first = alarmed(with_fault(clean, tmp_path, cart=0.5).process(END))
    alert = first["all"]
    # the fault begins at 12:00; bucket 12:00-12:05 closes at 12:05 and is final five minutes later, at 12:10
    assert alert.bucket_start == FAULT_AT and alert.alert_time == FAULT_AT + timedelta(minutes=10)
    assert alert.alarm.onset == FAULT_AT
    assert "stage:checkout_start" not in first and "stage:checkout_completion" not in first  # the stages did not change


def test_every_kpi_monitor_sees_a_shop_wide_drop(clean, tmp_path):
    first = alarmed(with_fault(clean, tmp_path, cart=0.5).process(END))
    kpi_monitors = {m.name for m in MONITORS if not m.is_stage}
    assert kpi_monitors <= set(first)
    toys = first["category:toys"]  # the smallest slice takes longer but is found (the tuner measures how much longer)
    assert first["all"].alert_time < toys.alert_time <= FAULT_AT + timedelta(minutes=60)


def test_a_drop_confined_to_apparel_is_found_by_the_apparel_monitor_and_only_the_apparel_monitor_among_categories(
    clean, tmp_path
):
    first = alarmed(with_fault(clean, tmp_path, cart=0.5, cells=lambda cell: cell[1] == "apparel").process(END))
    assert "category:apparel" in first and first["category:apparel"].alert_time - FAULT_AT <= timedelta(minutes=30)
    for other in ("category:home", "category:beauty", "category:toys", "category:electronics"):
        assert other not in first, other


def test_a_checkout_completion_fault_alarms_the_completion_monitor_and_nothing_else(clean, tmp_path):
    first = alarmed(with_fault(clean, tmp_path, completion=0.7).process(END))
    assert set(first) == {"stage:checkout_completion"}
    # a stage monitor is final at its bucket's end: no five-minute wait
    assert first["stage:checkout_completion"].alert_time == first["stage:checkout_completion"].bucket_start + timedelta(minutes=5)


def test_a_checkout_start_fault_alarms_the_start_monitor_and_nothing_else(clean, tmp_path):
    first = alarmed(with_fault(clean, tmp_path, checkout_start=0.7).process(END))
    assert set(first) == {"stage:checkout_start"}


def test_clicks_falling_is_a_kpi_drop_too(clean, tmp_path):
    assert "all" in alarmed(with_fault(clean, tmp_path, click=0.5).process(END))


# ------------------------------------------------------------------------------------------------------------ the rules
def test_a_missing_bucket_is_unknown_and_never_counted_as_zero(clean, tmp_path):
    path = copy_of(clean, tmp_path / "gap.db")
    replace_from(path, SPEC, DAY8, 1440, seed=12, gaps=[(at(10, 0), at(10, 15))])  # three buckets without a row
    detector = engine(path)
    detections = detector.process(now(10, 12))  # the gap itself, the last bucket processed is 10:05
    assert detections == []  # a gap of zeros would have looked like a collapse
    state = detector.view()["all"]
    assert state.status == UNKNOWN and state.detail == "missing data" and state.cusum.s == 0 and state.last_bucket < at(10, 0)


def test_a_monitor_with_a_hole_in_its_last_hour_is_suppressed_and_says_so(clean, tmp_path):
    path = copy_of(clean, tmp_path / "gap.db")
    replace_from(path, SPEC, DAY8, 1440, seed=12, gaps=[(at(10, 0), at(10, 20))])  # four of twelve buckets: more than 20%
    detector = engine(path)
    detector.process(now(10, 30))
    assert detector.view()["all"].status == SUPPRESSED


def test_a_fault_that_starts_in_a_gap_alarms_after_two_complete_buckets(clean, tmp_path):
    path = copy_of(clean, tmp_path / "gap.db")
    replace_from(path, SPEC, DAY8, 1440, seed=12, fault=Fault(start=at(10, 0), cart=0.5), gaps=[(at(10, 0), at(10, 20))])
    detector = engine(path)
    assert alarmed(detector.process(now(10, 30))) == {}  # only 10:20 is final; still suppressed
    assert detector.view()["all"].status == SUPPRESSED
    first = alarmed(detector.process(now(10, 35)))["all"]
    assert first.alert_time == at(10, 35)  # 10:20 and 10:25 are complete, final and enough to trust
    assert first.alarm.onset == at(10, 20)  # no fabricated events from the missing buckets


def test_another_missing_bucket_resets_recovery_streak(clean, tmp_path):
    path = copy_of(clean, tmp_path / "intermittent-gap.db")
    replace_from(
        path, SPEC, DAY8, 1440, seed=12,
        gaps=[(at(10, 0), at(10, 20)), (at(10, 25), at(10, 30))],
    )
    detector = engine(path)
    detector.process(now(10, 30))  # first complete bucket: 10:20
    assert detector.view()["all"].complete_streak == 1
    detector.process(now(10, 35))  # 10:25 is missing again
    assert detector.view()["all"].status == SUPPRESSED
    assert detector.view()["all"].complete_streak == 0
    detector.process(now(10, 40))  # 10:30 is complete but one is not enough
    assert detector.view()["all"].status == SUPPRESSED
    detector.process(now(10, 45))  # second complete bucket
    assert detector.view()["all"].status == OK


def test_replay_after_restart_recovers_on_complete_buckets_without_erasing_history(clean, tmp_path):
    path = copy_of(clean, tmp_path / "restart-gap.db")
    replace_from(path, SPEC, DAY8, 1440, seed=12, gaps=[(at(10, 0), at(10, 55))])
    detector = engine(path)
    detector.process(now(11, 0))  # last final bucket is 10:50, still missing
    assert detector.view()["all"].status == SUPPRESSED
    detector.process(now(11, 5))  # 10:55 is the first complete bucket
    assert detector.view()["all"].status == SUPPRESSED
    detector.process(now(11, 10))  # 11:00 is the second
    assert detector.view()["all"].status == OK
    assert sum(detector.view()["all"].recent_missing) > 0  # still missing, not silently filled


def test_with_less_than_seven_days_of_history_nothing_alarms_and_the_monitors_say_they_are_learning(tmp_path):
    path = make_history(tmp_path / "young.db", SPEC, days=6, seed=3, fault=Fault(start=START + timedelta(days=5), cart=0.5))
    detector = engine(path)
    assert detector.process(datetime(2026, 1, 7, tzinfo=UTC)) == []  # a catastrophic drop on day 6, and not a sound
    assert {state.status for state in detector.view().values()} == {LEARNING}
    assert detector.view()["all"].detail == "learning, no alerts yet"


def test_a_slice_with_too_little_traffic_is_skipped_and_the_tile_says_how_little(tmp_path):
    path = make_history(tmp_path / "quiet.db", SPEC, days=8, seed=5, volume=0.03)  # a thirtieth of the traffic
    detector = engine(path)
    detector.process(END)
    states = detector.view()
    assert states["all"].status == OK  # 80 or so sessions a bucket is enough
    assert states["category:toys"].status == UNKNOWN and states["category:toys"].detail.startswith("insufficient data (")
    assert states["category:toys"].detail.endswith("sessions)")
    assert states["stage:checkout_completion"].detail.endswith("events)")


def test_a_monitor_in_alarm_says_so(clean, tmp_path):
    detector = with_fault(clean, tmp_path, cart=0.5)
    detector.process(now(12, 30))
    assert detector.view()["all"].status == ALARM and detector.view()["stage:checkout_completion"].status == OK


# ------------------------------------------------------------------------------------------------------------ determinism
def test_the_same_data_gives_the_same_alarms_twice(clean, tmp_path):
    one = with_fault(clean, tmp_path, cart=0.5, cells=lambda cell: cell[2] == "ios").process(END)
    two = with_fault(clean, tmp_path, cart=0.5, cells=lambda cell: cell[2] == "ios").process(END)
    assert one == two and any(d.alarm for d in one)


def test_a_detector_that_watched_all_along_and_one_that_starts_later_reach_the_same_alarms(clean, tmp_path):
    path = copy_of(clean, tmp_path / "faulted.db")
    replace_from(path, SPEC, DAY8, 1440, seed=12, fault=Fault(start=FAULT_AT, cart=0.5))
    watcher, late = engine(path), engine(path)
    seen = []
    for step in range(0, 150, 5):  # every five minutes from 11:50 to 14:15
        seen += watcher.process(now(11, 50) + timedelta(minutes=step))
    replayed = late.process(now(14, 15))  # starts after the fact: replays the last 48 hours
    assert [(d.monitor, d.bucket_start, round(d.alarm.s, 6) if d.alarm else None) for d in seen] == [
        (d.monitor, d.bucket_start, round(d.alarm.s, 6) if d.alarm else None) for d in replayed
    ]


# ------------------------------------------------------------------------------------------------------------ baseline
def baselines(path, excluded=lambda start, end: False) -> Baselines:
    return Baselines(open_read_only(path), MONITORS, SPEC.shop.cells(), SPEC.thresholds.gap_rules.min_minutes_present, excluded)


def test_the_baseline_is_the_pooled_rate_of_the_same_hour_over_seven_days(clean):
    rate = baselines(clean).rates_at(at(10, 35))["all"]  # whatever bucket of the 10 o'clock hour
    expected_kpi = SPEC.shop.scale.click_share * SPEC.shop.scale.cart_per_click
    assert rate.p0 == pytest.approx(expected_kpi, abs=0.002)
    assert rate.n_base == pytest.approx(7 * 12 * 5 * 555.6, rel=0.02)  # 84 buckets of about 2,778 sessions


def test_a_missing_hour_on_one_day_shrinks_the_baseline_without_biasing_it(clean, tmp_path):
    path = copy_of(clean, tmp_path / "hole.db")
    import sqlite3

    db = sqlite3.connect(path)
    db.execute("DELETE FROM minute_agg WHERE minute >= '2026-01-05T10:00' AND minute < '2026-01-05T11:00'")
    db.commit()
    db.close()
    full, holed = baselines(clean).rates_at(at(10, 0))["all"], baselines(path).rates_at(at(10, 0))["all"]
    assert holed.n_base == pytest.approx(full.n_base * 6 / 7, rel=0.02)
    assert holed.p0 == pytest.approx(full.p0, abs=0.002)


def test_buckets_inside_a_known_incident_window_are_left_out_of_the_baseline(tmp_path):
    day3 = START + timedelta(days=2)
    path = make_history(
        tmp_path / "old-fault.db", SPEC, days=8, seed=9, fault=Fault(start=day3, end=day3 + timedelta(days=1), cart=0.5)
    )
    contaminated = baselines(path).rates_at(at(10, 0))["all"]
    careful = baselines(path, excluded=lambda start, end: day3 <= start < day3 + timedelta(days=1)).rates_at(at(10, 0))["all"]
    truth = SPEC.shop.scale.click_share * SPEC.shop.scale.cart_per_click
    assert careful.p0 == pytest.approx(truth, abs=0.002)
    assert contaminated.p0 < truth - 0.004  # one day in seven at half the KPI drags the baseline down by 7%


# ------------------------------------------------------------------------------------------------------- k, h and scale
def test_the_engine_uses_each_monitors_own_tuned_k_h_and_scale(clean):
    detector = engine(clean)
    rate = detector.baselines.rates_at(DAY8 + timedelta(hours=10))
    chosen = SPEC.thresholds.detector.monitors
    for monitor in MONITORS:
        k, h, scale = detector.parameters(monitor, rate[monitor.name])
        assert (k, h, scale) == (chosen[monitor.name]["k"], chosen[monitor.name]["h"], chosen[monitor.name]["scale"]), (
            monitor.name
        )
    assert chosen["stage:checkout_completion"]["scale"] > 1.5 > chosen["all"]["scale"]


def test_before_the_tuner_has_run_the_engine_falls_back_to_the_design_formulas_with_a_scale_of_one(clean):
    untuned = SPEC.thresholds.model_copy(update={"detector": SPEC.thresholds.detector.model_copy(update={"monitors": {}})})
    detector = Detector(open_read_only(clean), untuned, MONITORS, SPEC.shop.cells())
    monitor = MONITORS[0]
    k, h, scale = detector.parameters(monitor, detector.baselines.rates_at(DAY8 + timedelta(hours=10))[monitor.name])
    assert scale == 1.0 and k == pytest.approx(1.7, abs=0.1) and 2.0 < h < 3.0  # the whole shop: k about 1.7, h about 2.4


def test_a_larger_scale_makes_a_monitor_slower_to_alarm_on_the_same_shortfall(clean, tmp_path):
    """The same data, the same monitor, the same k and h: dividing its score by a larger scale delays or prevents the alarm."""
    path = copy_of(clean, tmp_path / "faulted.db")
    replace_from(path, SPEC, DAY8, 1440, seed=12, fault=Fault(start=FAULT_AT, completion=0.9))  # a 10% drop in completion

    def alert_after(scale):
        chosen = {**SPEC.thresholds.detector.monitors}
        chosen["stage:checkout_completion"] = {**chosen["stage:checkout_completion"], "scale": scale}
        thresholds = SPEC.thresholds.model_copy(
            update={"detector": SPEC.thresholds.detector.model_copy(update={"monitors": chosen})}
        )
        found = alarmed(Detector(open_read_only(path), thresholds, MONITORS, SPEC.shop.cells()).process(END))
        return found.get("stage:checkout_completion")

    plain, wide = alert_after(1.0), alert_after(4.0)
    assert plain is not None and (wide is None or wide.alert_time > plain.alert_time)
