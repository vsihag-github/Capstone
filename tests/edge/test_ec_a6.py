# EC-A6 (group A, built in step 4): Data gap or ingestion lag
# Required behaviour: P9
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from incident_fixture import MONITORS, SPEC, open_service
from rca.console.app import app
from telemetry_fixture import START, copy_of, replace_from

DAY8 = START + timedelta(days=7)


def run(service, until: datetime) -> list[set[str]]:
    """Tick every five minutes up to `until`, noting the set of monitor statuses the API shows after each tick."""
    client, seen = TestClient(app), []
    while service.clock.now() < until:
        service.clock.advance(300)
        service.loop.tick()
        seen.append({m["status"] for m in client.get("/api/monitors").json()["monitors"]})
    return seen


def test_ec_a6(synthetic_history, tmp_path):
    """P9: a missing bucket is unknown, never zero, and a monitor with more than a fifth of its last hour missing is
    suppressed and says so. A gap in the data and a stalled feed (ingestion lag) are the same to the detector: no alert and
    no incident."""
    gap = (datetime(2026, 1, 8, 10, 0), datetime(2026, 1, 8, 10, 20))
    path = copy_of(synthetic_history, tmp_path / "gap.db")
    replace_from(path, SPEC, DAY8, 1440, seed=12, gaps=[gap])  # the world's telemetry writer was down for twenty minutes
    service = open_service(tmp_path, path, now=datetime(2026, 1, 8, 9, 30, 5, tzinfo=UTC))
    service.loop.tick()
    seen = run(service, datetime(2026, 1, 8, 11, 30, tzinfo=UTC))
    assert any("suppressed (data gap)" in statuses for statuses in seen)  # said so while it lasted
    assert seen[-1] == {"ok"}  # and trusted again once the missing buckets left the last hour
    kinds = [e["kind"] for e in service.store.events()]
    assert kinds.count("monitor_suppressed") == kinds.count("monitor_resumed") == len(MONITORS)
    assert service.store.incidents() == []  # a gap is not a collapse

    stalled = copy_of(synthetic_history, tmp_path / "stalled.db")
    replace_from(stalled, SPEC, DAY8, 12 * 60 + 30, seed=12)  # the feed stops at 12:30 and does not come back
    lag = open_service(tmp_path / "lagged", stalled, now=datetime(2026, 1, 8, 12, 30, 5, tzinfo=UTC))
    lag.loop.tick()
    assert run(lag, datetime(2026, 1, 8, 13, 5, tzinfo=UTC))[-1] == {"suppressed (data gap)"}
    assert lag.store.incidents() == []  # silence is not a drop
