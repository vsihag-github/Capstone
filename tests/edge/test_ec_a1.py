# EC-A1 (group A, built in step 4): Alert storm: many monitors alarm together
# Required behaviour: One incident listing all alarming slices (D7); the list collapses beyond 6
from datetime import UTC, datetime, timedelta

from incident_fixture import SPEC, make_loop, serve
from telemetry_fixture import START, Fault, copy_of, replace_from

DAY8 = START + timedelta(days=7)


def test_ec_a1(synthetic_history, tmp_path):
    """A shop-wide halving: every KPI monitor alarms, each at its own pace, over half an hour. One incident lists them all,
    and the screen collapses the list beyond six while the incident itself (what the investigator reads) keeps every slice."""
    path = copy_of(synthetic_history, tmp_path / "storm.db")
    replace_from(path, SPEC, DAY8, 1440, seed=12, fault=Fault(start=DAY8 + timedelta(hours=12), cart=0.5))
    loop = make_loop(path, tmp_path, datetime(2026, 1, 8, 14, 0, 5, tzinfo=UTC))
    loop.tick()
    client, _ = serve(loop.manager, loop.clock.now())
    (card,) = client.get("/api/incidents").json()  # one incident, not one per monitor
    slices = card["slices"]
    assert slices["total"] >= 8 and len(slices["shown"]) == 6 and slices["hidden"] == slices["total"] - 6
    detail = client.get(f"/api/incidents/{card['id']}").json()
    assert len(detail["all_slices"]) == slices["total"] and len(detail["alarms"]) == slices["total"]
    assert [e["kind"] for e in detail["events"]].count("incident_opened") == 1  # one notice for the whole storm
