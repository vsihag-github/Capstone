"""The operator: list, preview, inject, schedule, recover and reset incidents (plan step 2, "done when")."""

from datetime import timedelta

import pytest

from rca.core.constants import INJECTION_SETTLE_MINUTES
from rca.core.spec import load_spec
from rca.shop.operator import IncidentActive, UnknownIncident


def knob(label: str, name: str, fault: int = 0) -> float:
    """A knob of a scripted incident as the spec has it now (calibration moves these, so tests must not copy them)."""
    return next(i for i in load_spec().checklist.incident if i.id == label).faults[fault].knobs[name]


SPEC = load_spec()
LABELS = [i.id for i in SPEC.checklist.incident]
DELAYED = [i.id for i in SPEC.checklist.incident if any(f.start_offset_minutes > 0 for f in i.faults)]


def test_the_checklist_is_listed_with_titles_and_demo_roles(operator):
    rows = operator.incidents()
    assert [r["id"] for r in rows] == LABELS and all(r["title"] for r in rows)
    assert next(r for r in rows if r["id"] == "CL-01")["demo_role"] == "B"


def test_an_unknown_incident_is_refused(operator):
    with pytest.raises(UnknownIncident):
        operator.inject("CL-99")
    with pytest.raises(UnknownIncident):
        operator.preview("CL-99")


def test_a_preview_changes_nothing(world, operator, truth):
    before, rows = world.snapshot(), (len(world.telemetry.changes()), len(world.telemetry.artifacts()), world.telemetry.quirks())
    for label in LABELS:
        operator.preview(label)
    assert world.snapshot() == before and truth.markers() == []
    assert rows == (len(world.telemetry.changes()), len(world.telemetry.artifacts()), world.telemetry.quirks())


@pytest.mark.parametrize("label", LABELS)
def test_the_preview_lists_what_the_injection_then_does(world, operator, truth, fake_clock, label):
    plan = operator.preview(label)
    incident = operator.incident(label)
    operator.inject(label)
    fake_clock.advance(3 * 3600)
    operator.tick()  # everything scheduled has happened by now
    assert len(truth.injections(truth.markers()[0]["id"])) == sum(1 for c in plan["changes"] if "recovers" not in c["what"])
    assert len([q for q in world.telemetry.quirks()]) == len(plan["quirks"]) == len(incident.quirks)
    assert len(world.telemetry.artifacts()) == len(plan["artifacts"])
    decoy_rows = [c for c in world.telemetry.changes() if c.note in {d.text for d in incident.decoys}]
    assert len(decoy_rows) == len(plan["decoys"])


@pytest.mark.parametrize("label", LABELS)
def test_every_incident_injects_and_a_reset_restores_the_baseline(world, operator, truth, label):
    operator.inject(label)
    assert world.snapshot() != world.baseline() or label == "CL-09"  # CL-09's fault is a device bug (also a state change)
    assert truth.markers()[0]["label"] == label
    operator.reset()
    assert world.snapshot() == world.baseline()
    assert all(m["end"] for m in truth.markers()) and truth.injections(open_only=True) == [] and truth.pending() == []


def test_the_truth_records_the_incident_and_each_injection(world, operator, truth):
    result = operator.inject("CL-01")
    incident = truth.incident(result["truth_id"])
    assert (incident["label"], incident["kind"], incident["causes"], incident["set_name"]) == (
        "CL-01",
        "single",
        ["ranking"],
        "live",
    )
    assert incident["magnitude"] == 0.50 and "RC-9001" in incident["fingerprint"]
    (injection,) = truth.injections(result["truth_id"])
    assert (
        injection["cause"] == "ranking"
        and injection["knob"] == "ranker_weights"
        and injection["knobs"]["popularity_weight"] == knob("CL-01", "popularity_weight")
    )
    assert world.telemetry.change(injection["change_id"]).type == "ranker_config"


def test_one_incident_at_a_time(operator, fake_clock):
    operator.inject("CL-01")
    with pytest.raises(IncidentActive):
        operator.inject("CL-02")
    operator.reset()
    with pytest.raises(IncidentActive, match="settling"):  # the detector needs time to settle after a reset
        operator.inject("CL-02")
    fake_clock.advance(INJECTION_SETTLE_MINUTES * 60)
    operator.inject("CL-02")


def test_a_fault_with_a_later_start_waits_for_its_time(world, operator, truth, fake_clock):
    label = DELAYED[0]
    incident = operator.incident(label)
    late = max(f.start_offset_minutes for f in incident.faults)
    result = operator.inject(label)
    started = len(truth.injections(result["truth_id"]))
    assert result["scheduled"] >= 1 and started < len(incident.faults) + 1
    fake_clock.advance((late - 1) * 60)
    operator.tick()
    assert len(truth.injections(result["truth_id"])) == started  # not yet
    fake_clock.advance(2 * 60)
    assert operator.tick() >= 1
    assert len(truth.injections(result["truth_id"])) > started


def test_a_transient_incident_recovers_by_itself_and_ends(world, operator, truth, fake_clock):
    result = operator.inject("CL-10")
    lasts = operator.incident("CL-10").faults[0].duration_minutes
    assert world.latency_factor("search") == knob("CL-10", "slowdown_factor") and operator.active()
    fake_clock.advance((lasts - 1) * 60)
    operator.tick()
    assert world.latency_factor("search") == knob("CL-10", "slowdown_factor")
    fake_clock.advance(2 * 60)
    operator.tick()
    assert world.latency_factor("search") == 1.0 and not operator.active()
    assert truth.incident(result["truth_id"])["ended"] is not None and truth.injections(open_only=True) == []
    assert world.telemetry.changes() == [] or all(c.type != "deploy" for c in world.telemetry.changes())  # no deploy entry for it


def test_a_change_log_gap_hides_the_faults_own_entry_but_not_a_decoys(world, operator, fake_clock):
    operator.inject("CL-09")
    changes = world.telemetry.changes()
    assert [c for c in changes if c.type == "app_release"] == []  # the gap covers the release
    assert len(world.telemetry.quirks()) == 2


def test_a_decoy_is_a_real_earlier_entry_in_the_change_log(world, operator, fake_clock):
    operator.inject("CL-02")
    decoy = next(c for c in world.telemetry.changes() if c.type == "ranker_config")
    assert decoy.ts.startswith((fake_clock.now() - timedelta(minutes=90)).strftime("%Y-%m-%dT%H:%M"))
    assert "freshness_weight 0.100 to 0.105" in decoy.note and world.settings_for("home")["freshness_weight"] == 0.105


def test_artifacts_appear_when_they_exist_and_never_before(world, operator, truth, fake_clock):
    result = operator.inject("CL-02")
    now = fake_clock.now()
    assert all(row[1] <= now.isoformat() for row in world.telemetry.artifacts())  # nothing from the future
    published = len(world.telemetry.artifacts())
    assert result["artifacts"] == len(truth.artifact_truth(result["truth_id"])) >= published
    fake_clock.advance(2 * 3600)
    operator.tick()
    assert len(world.telemetry.artifacts()) == result["artifacts"]


def test_the_truth_labels_every_artifact_with_its_group_role_and_cause(truth, operator):
    result = operator.inject("CL-02")
    labels = truth.artifact_truth(result["truth_id"])
    assert labels and {row["role"] for row in labels} <= {"relevant", "misleading", "decoy", "outside"}
    assert any(row["role"] == "relevant" and row["cause"] == "inventory" for row in labels)


def test_the_same_incident_gives_the_same_artifacts(tmp_path, small_catalog_path, fake_clock):
    from rca.shop.operator import Operator
    from rca.shop.world import World
    from rca.truth.store import TruthStore

    texts = []
    for run in ("a", "b"):
        world = World(tmp_path / run, SPEC, fake_clock, small_catalog_path)
        truth = TruthStore(tmp_path / run / "truth.db")
        Operator(world, truth).inject("CL-02")
        texts.append([(a[2], a[4]) for a in world.telemetry.artifacts()])
        world.close(), truth.close()
    assert texts[0] == texts[1] and texts[0]


def test_a_failed_scheduled_action_is_marked_and_does_not_stop_the_rest(operator, truth, fake_clock, monkeypatch):
    operator.inject("CL-10")
    monkeypatch.setattr(operator, "_do", lambda item: (_ for _ in ()).throw(RuntimeError("boom")))
    fake_clock.advance(15 * 60)
    assert operator.tick() == 0 and truth.pending() == []


def test_a_tick_with_nothing_due_does_nothing(operator):
    assert operator.tick() == 0


def test_a_reset_cancels_what_was_scheduled_and_marks_the_end(operator, truth, world, fake_clock):
    label = DELAYED[0]
    operator.inject(label)
    summary = operator.reset()
    assert summary["reset"] and summary["cancelled"] >= 1 and truth.pending() == []
    fake_clock.advance(6 * 3600)
    assert operator.tick() == 0 and world.snapshot() == world.baseline()


# what a real team would have logged for each kind of fault (an empty set: nothing, as in a real shop)
LOGGED_AS = {
    "ranking": {"ranker_config"},
    "inventory": {"feed_sync"},
    "traffic_mix": {"campaign"},
    "latency": {"deploy"},
    "delivery_fee": {"shipping_policy"},
    "payment_failure": set(),
    "ios_cart_break": {"app_release"},
    "android_cart_break": {"app_release"},
    "web_click_break": {"app_release"},
}


def expected_entry_types(incident) -> set[str]:
    types = set()
    for fault in incident.faults:
        if fault.cause == "price_promo":
            types |= {"price_list"} if "price_multiplier" in fault.knobs else set()
            types |= {"promotion"} if "promotion_coverage_multiplier" in fault.knobs else set()
        elif fault.cause == "latency":
            types |= LOGGED_AS["latency"] if fault.deployment else set()  # a slowdown with no deploy is silent
        else:
            types |= LOGGED_AS[fault.kind]
    types |= {d.type for d in incident.decoys}
    return types


@pytest.mark.parametrize("label", LABELS)
def test_every_incident_writes_the_change_log_rows_a_real_team_would(world, operator, fake_clock, label):
    incident = operator.incident(label)
    operator.inject(label)
    fake_clock.advance(3 * 3600)
    operator.tick()
    written = {c.type for c in world.telemetry.changes()}
    expected = expected_entry_types(incident)
    if any(q.kind == "change_log_empty_window" for q in incident.quirks):
        expected = {d.type for d in incident.decoys}  # the gap hides the fault's own entries on purpose
    assert written == expected, f"{label}: wrote {sorted(written)}, expected {sorted(expected)}"


# ------------------------------------------------------------------------------------------ beginning on a bucket boundary
def test_only_cl10_begins_on_a_bucket_boundary():
    assert [i.id for i in SPEC.checklist.incident if any(f.align_to_bucket for f in i.faults)] == ["CL-10"]


def test_a_fault_that_begins_on_a_boundary_starts_at_once_when_the_clock_is_already_on_one(world, operator, fake_clock):
    operator.inject("CL-10")  # the fake clock begins on the hour, which is on a boundary
    assert world.latency_factor("search") == knob("CL-10", "slowdown_factor")


def test_otherwise_it_waits_for_the_next_boundary_and_counts_its_length_from_the_real_start(world, operator, truth, fake_clock):
    lasts = operator.incident("CL-10").faults[0].duration_minutes
    fake_clock.advance(2 * 60 + 20)  # 00:02:20: the next boundary is 00:05:00, two minutes forty seconds away
    result = operator.inject("CL-10")
    assert world.latency_factor("search") == 1.0 and result["scheduled"] >= 1 and operator.active()
    fake_clock.advance(2 * 60 + 39)  # 00:04:59
    operator.tick()
    assert world.latency_factor("search") == 1.0
    fake_clock.advance(1)  # 00:05:00
    operator.tick()
    assert world.latency_factor("search") == knob("CL-10", "slowdown_factor")
    fake_clock.advance(lasts * 60 - 1)  # one second before it is over, counted from 00:05:00 and not from the press at 00:02:20
    operator.tick()
    assert world.latency_factor("search") == knob("CL-10", "slowdown_factor")
    fake_clock.advance(1)
    operator.tick()
    assert world.latency_factor("search") == 1.0 and not operator.active()


def test_the_preview_shows_the_same_wait_and_the_same_end(operator, fake_clock):
    lasts = operator.incident("CL-10").faults[0].duration_minutes
    fake_clock.advance(2 * 60)  # three minutes to the boundary
    changes = operator.preview("CL-10")["changes"]
    assert [c["when_minutes"] for c in changes] == [pytest.approx(3.0), pytest.approx(3.0 + lasts)]
    fake_clock.advance(60)
    assert [c["when_minutes"] for c in operator.preview("CL-10")["changes"]][0] == pytest.approx(2.0)  # and it follows the clock


def test_a_fault_that_does_not_ask_for_a_boundary_ignores_where_the_clock_is(world, operator, fake_clock):
    fake_clock.advance(2 * 60 + 20)
    operator.inject("CL-05")
    assert world.latency_factor("search") == knob("CL-05", "slowdown_factor")  # at once, mid-bucket
