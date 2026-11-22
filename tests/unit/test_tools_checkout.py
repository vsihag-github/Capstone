"""Checkout tool: dimensional evidence only when the published observation coverage exists."""

import sqlite3
from datetime import timedelta

import pytest

from rca.shop.recorder import Recorder
from rca.telemetry.schema import minute_key
from rca.tools import call_tool
from tools_fixture import FAULT_START, build, context


@pytest.fixture
def ctx(tmp_path):
    folder = build(tmp_path)
    minute = minute_key(FAULT_START)
    baseline = minute_key(FAULT_START - timedelta(days=1))
    rows = [
        (baseline, "payment_attempt", "primary", 100),
        (baseline, "payment_failure", "primary", 5),
        (baseline, "payment_attempt", "backup", 40),
        (baseline, "payment_failure", "backup", 4),
        (minute, "payment_attempt", "primary", 50),
        (minute, "payment_failure", "primary", 10),
        (minute, "payment_attempt", "backup", 20),
        (minute, "payment_failure", "backup", 1),
        (minute, "cart_fee", "charged", 6),
        (minute, "cart_fee", "free", 4),
        (baseline, "cart_fee", "charged", 2),
        (baseline, "cart_fee", "free", 8),
        (minute, "promo_error", "SAVE", 3),
        (minute, "promo_expired", "SAVE", 3),
        (minute_key(FAULT_START + timedelta(minutes=5)), "payment_attempt", "primary", 1000),
    ]
    with sqlite3.connect(folder / "telemetry.db") as db:
        db.executemany("INSERT INTO checkout_observations VALUES (?, ?, ?, ?)", rows)
        db.execute(
            "INSERT INTO change_log VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "PROMO-1",
                (FAULT_START - timedelta(minutes=3)).isoformat(),
                "promotion",
                "promo-code:SAVE",
                "None",
                (FAULT_START - timedelta(minutes=2)).isoformat(),
                "operator",
                "ended",
            ),
        )
    tool_ctx = context(folder)
    yield tool_ctx
    tool_ctx.telemetry.close()


def run(ctx, kind, start=FAULT_START, end=None):
    return call_tool(
        "checkout_diagnostics",
        {
            "kind": kind,
            "start": start.isoformat(),
            "end": (end or start + timedelta(minutes=5)).isoformat(),
        },
        ctx,
    )


def test_route_rates_are_attempt_based_and_unobserved_routes_are_not_zero(ctx):
    result = run(ctx, "payment")
    assert result.status == "ok", result.reason
    assert result.numbers["primary_failure_pct"] == 20
    assert result.numbers["primary_failure_ratio"] == 4
    assert result.numbers["backup_failure_pct"] == 5
    assert result.numbers["backup_failure_ratio"] == 0.5
    assert result.data["routes"]["primary"]["attempts"] == 50
    assert result.numbers["route_failure_pct"] == 20
    assert result.data["routes"]["backup"]["failures"] == 1
    assert run(ctx, "payment", FAULT_START + timedelta(minutes=5)).data["routes"] == {}


def test_fee_share_is_of_observed_checkout_carts_not_all_cart_events(ctx):
    result = run(ctx, "delivery_fee")
    assert result.status == "ok"
    assert result.numbers["fee_charged_pct"] == 60
    assert result.numbers["fee_charged_base_pct"] == 20
    assert "checkout starts" in result.data["fee_coverage"]


def test_promo_failure_code_and_published_end_are_distinct_from_unknown_code(ctx):
    result = run(ctx, "promo_codes")
    assert result.status == "ok"
    assert result.data["top_failing_codes"] == [
        {
            "code": "SAVE",
            "untrusted": True,
            "errors": 3,
            "expired_errors": 3,
            "published_end": (FAULT_START - timedelta(minutes=2)).isoformat(),
        }
    ]
    assert result.numbers["code_end_minutes_before_onset"] == 2


def test_legacy_telemetry_without_observation_table_falls_back_without_route_claim(ctx):
    # A historical DB may predate the new dimension table entirely.
    path = ctx.telemetry.execute("PRAGMA database_list").fetchone()[2]
    ctx.telemetry.close()
    with sqlite3.connect(path) as db:
        db.execute("DROP TABLE checkout_observations")
    from rca.telemetry.reader import open_read_only

    ctx.telemetry = open_read_only(path, any_thread=True)
    result = run(ctx, "payment")
    assert result.status == "ok" and "route_failure_pct" not in result.numbers
    assert "payment_failure_pct" in result.numbers
    assert "route-labelled" in result.data["limits"][0]


def test_live_recorder_flush_publishes_only_aggregate_dimensions(world):
    recorder = Recorder(world, tracked=[])
    query_id = int(world.catalog.query_ids[0])
    recorder.search("visitor", query_id, "web", None)
    recorder.checkout_start("visitor")
    recorder.cart_fee("visitor", True)
    recorder.payment_attempt("visitor", "primary")
    recorder.payment_failure("visitor", "primary")
    recorder.promo_code_error("visitor", "SAVE", expired=True)
    recorder.flush()
    with sqlite3.connect(world.telemetry.path) as db:
        rows = db.execute("SELECT metric, dimension, n FROM checkout_observations ORDER BY metric").fetchall()
    assert rows == [
        ("cart_fee", "charged", 1),
        ("payment_attempt", "primary", 1),
        ("payment_failure", "primary", 1),
        ("promo_error", "SAVE", 1),
        ("promo_expired", "SAVE", 1),
    ]
    recorder.flush()
    with sqlite3.connect(world.telemetry.path) as db:
        assert db.execute("SELECT SUM(n) FROM checkout_observations").fetchone() == (5,)


def test_no_future_and_no_fake_route_baseline(ctx):
    result = run(ctx, "payment", FAULT_START, FAULT_START + timedelta(minutes=10))
    assert result.data["routes"]["primary"]["attempts"] == 1050
    assert run(ctx, "payment", FAULT_START + timedelta(minutes=10), FAULT_START + timedelta(minutes=15)).data["routes"] == {}
    assert run(ctx, "payment", FAULT_START, ctx.as_of + timedelta(minutes=5)).status == "error"
