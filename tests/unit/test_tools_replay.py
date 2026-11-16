"""Replay uses published versions, the real labeled catalog, and only availability visible at the as-of time."""

import sqlite3
from datetime import timedelta

import pytest

from rca.core.clock import FakeClock
from rca.core.ranking import Catalog
from rca.core.spec import load_spec
from rca.telemetry.changelog import TelemetryDb
from rca.tools import call_tool
from rca.tools.replay import _availability
from tools_fixture import AS_OF, TODAY, context, utc


@pytest.fixture(scope="module")
def replay_data(tmp_path_factory, real_catalog_path):
    folder = tmp_path_factory.mktemp("replay-tools")
    spec = load_spec()
    catalog = Catalog(real_catalog_path)
    (folder / "catalog.db").symlink_to(real_catalog_path)
    telemetry = TelemetryDb(folder / "telemetry.db", FakeClock(utc(AS_OF)))
    normal = spec.ranker.normal()
    cl01 = next(incident for incident in spec.checklist.incident if incident.id == "CL-01")
    broken = {**normal, **cl01.faults[0].knobs}
    for version, settings, moment in (
        ("v41", normal, TODAY + timedelta(hours=10)),
        ("v42", broken, TODAY + timedelta(hours=12)),
        ("v43", normal, AS_OF + timedelta(hours=1)),
    ):
        telemetry.publish_config_version(version, "ranker", settings, "operator", version, ts=utc(moment))
    telemetry.close()
    return folder, catalog


@pytest.fixture
def ctx(replay_data):
    tool_ctx = context(replay_data[0])
    yield tool_ctx
    tool_ctx.telemetry.close()


def test_cl01_replay_quality_declines_with_published_versions(ctx):
    result = call_tool("replay_queries", {"top_n": 100}, ctx)
    assert result.status == "ok", result.reason
    assert result.data["from_version"] == "v41" and result.data["to_version"] == "v42"
    assert result.numbers["n_queries"] == 100
    assert result.numbers["quality_now"] < result.numbers["quality_base"] * 0.85
    assert result.numbers["quality_change_pct"] > 15
    assert len(result.data["examples"]) == 3
    assert any(example["before"] != example["after"] for example in result.data["examples"])
    assert all(len(example[side]) == 5 for example in result.data["examples"] for side in ("before", "after"))
    assert call_tool("replay_queries", {"top_n": 100}, ctx) == result


def test_future_version_and_bad_arguments_are_refused(ctx):
    for args in ({"to_version": "v43"}, {"from_version": "v43"}, {"to_version": "missing"}, {"top_n": 0}):
        assert call_tool("replay_queries", args, ctx).status == "error"
    assert call_tool("replay_queries", {"from_version": "v42", "to_version": "v41"}, ctx).numbers[
        "quality_change_pct"
    ] < 0


def test_availability_uses_latest_completed_hour_not_future_or_partial(ctx, replay_data):
    catalog = replay_data[1]
    product = int(catalog.product_ids[0])
    unseen = int(catalog.product_ids[1])
    # Completed hour 14 is out of stock; completed hour 15 is in stock. The partial hour 16 and
    # hour 17 must not override the observed status, even when they already exist in telemetry.db.
    with sqlite3.connect(replay_data[0] / "telemetry.db") as db:
        db.executemany(
            "INSERT INTO item_hour (hour, item, impressions, unavailable_impressions) VALUES (?,?,?,?)",
            [
                ((AS_OF - timedelta(hours=2)).strftime("%Y-%m-%dT%H:00"), product, 10, 10),
                ((AS_OF - timedelta(hours=1)).strftime("%Y-%m-%dT%H:00"), product, 10, 0),
                (AS_OF.strftime("%Y-%m-%dT%H:00"), product, 10, 10),
                ((AS_OF + timedelta(hours=1)).strftime("%Y-%m-%dT%H:00"), product, 10, 10),
                (AS_OF.strftime("%Y-%m-%dT%H:00"), unseen, 10, 10),
            ],
        )
    unavailable, observed = _availability(ctx, catalog)
    assert observed == 1
    assert not unavailable[catalog.product_row[product]]
    assert unavailable[catalog.product_row[unseen]] == (not catalog.in_stock[catalog.product_row[unseen]])
    replay = call_tool("replay_queries", {}, ctx)
    assert replay.status == "ok" and replay.data["availability_observed_items"] == 1
    assert "completed" in replay.data["availability_limit"]
    # Rewind as-of into the formerly completed hour: its data is now partial.
    earlier = context(replay_data[0], as_of=AS_OF - timedelta(minutes=30))
    try:
        prior, prior_observed = _availability(earlier, catalog)
        assert prior_observed == 1
        assert prior[catalog.product_row[product]]
        assert call_tool("replay_queries", {}, earlier).status == "ok"
    finally:
        earlier.telemetry.close()
