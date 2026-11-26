"""Published change and hourly snapshot tools against exact, hand-authored fixtures."""

import sqlite3
from datetime import timedelta

import pytest

from rca.tools import call_tool
from rca.tools.changes import parse_ts
from tools_fixture import AS_OF, FAULT_START, TODAY, build, context


@pytest.fixture(scope="module")
def published(tmp_path_factory):
    folder = build(tmp_path_factory.mktemp("published-tools"))
    path = folder / "telemetry.db"
    rows_price, rows_availability, hist = [], [], []
    for day in range(8):
        hour = TODAY - timedelta(days=7 - day) + timedelta(hours=12)
        current = day == 7
        for category in ("apparel", "toys"):
            rows_price.append((hour.strftime("%Y-%m-%dT%H:00"), category, 1.2 if current else 1.0, 0.1 if current else 0.2))
            rows_availability.append((hour.strftime("%Y-%m-%dT%H:00"), category, 0.2 if current else 0.1, 100))
            for minute in range(5):
                at = (hour + timedelta(minutes=minute)).strftime("%Y-%m-%dT%H:%M")
                hist.append((at, category, 10 if current else 3, 150))
    with sqlite3.connect(path) as db:
        db.executemany("INSERT INTO price_history VALUES (?, ?, ?, ?)", rows_price)
        db.executemany("INSERT INTO availability_hourly VALUES (?, ?, ?, ?)", rows_availability)
        db.executemany("INSERT INTO lat_hist VALUES (?, ?, ?, ?)", hist)
        db.executemany(
            "INSERT INTO change_log VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    "CHG-1",
                    (FAULT_START - timedelta(minutes=10)).isoformat(),
                    "ranker_config",
                    "ranker",
                    "v1",
                    "v2",
                    "operator",
                    "new\x00 config",
                ),
                ("CHG-2", (AS_OF + timedelta(hours=1)).isoformat(), "ranker_config", "ranker", "v2", "v3", "operator", "future"),
            ],
        )
        db.executemany(
            "INSERT INTO config_versions VALUES (?, ?, ?, ?, ?, ?)",
            [
                ("v1", "ranker", (TODAY - timedelta(hours=1)).isoformat(), '{"weight": 1.0}', "operator", "before"),
                ("v2", "ranker", (FAULT_START - timedelta(minutes=10)).isoformat(), '{"weight": 2.0}', "operator", "now"),
                ("v3", "ranker", (AS_OF + timedelta(hours=1)).isoformat(), '{"weight": 3.0}', "operator", "future"),
            ],
        )
    return folder


@pytest.fixture
def ctx(published):
    tool_ctx = context(published)
    yield tool_ctx
    tool_ctx.telemetry.close()


def window():
    return {"start": (FAULT_START - timedelta(minutes=30)).isoformat(), "end": (FAULT_START + timedelta(hours=1)).isoformat()}


def test_change_log_distinguishes_empty_from_unavailable_and_cuts_future(ctx):
    present = call_tool("change_log", window(), ctx)
    assert present.status == "ok" and present.numbers["n_changes"] == 1
    assert present.numbers["change_minutes_before_onset"] == 10
    assert present.data["changes"][0]["note"] == "new config" and present.data["changes"][0]["untrusted"]
    empty = call_tool("change_log", {**window(), "types": ["shipping_policy"]}, ctx)
    assert empty.status == "ok" and empty.data["source_status"] == "available" and empty.numbers["n_changes"] == 0
    missing = call_tool("change_log", {**window(), "types": ["unknown"]}, ctx)
    assert missing.status == "error"


def test_config_diff_ignores_future_versions_and_computes_exact_change(ctx):
    diff = call_tool("config_diff", {}, ctx)
    assert diff.status == "ok" and diff.data["from"]["id"] == "v1" and diff.data["to"]["id"] == "v2"
    assert diff.numbers["max_setting_change_pct"] == 100 and diff.numbers["n_settings_changed"] == 1
    assert call_tool("config_diff", {"to_version": "v3"}, ctx).status == "error"


def test_price_and_availability_have_known_baselines(ctx):
    args = {"category": "apparel", "start": FAULT_START.isoformat(), "end": (FAULT_START + timedelta(minutes=5)).isoformat()}
    price = call_tool("price_promo_history", args, ctx)
    assert price.status == "ok" and price.numbers["price_index_change_pct"] == pytest.approx(20)
    assert price.numbers["promo_coverage_change_pct"] == pytest.approx(50)
    inventory = call_tool("inventory_stats", args, ctx)
    assert inventory.status == "ok" and inventory.numbers["unavailable_rise_points"] == pytest.approx(10)
    assert inventory.numbers["unavailable_base_pct"] == pytest.approx(10)


def test_price_snapshots_are_compared_per_category_across_mid_hour_onset(ctx):
    from rca.tools.base import IncidentContext

    onset = FAULT_START.replace(minute=30)
    ctx.incident = IncidentContext(onset=onset)
    before = onset.replace(minute=0).strftime("%Y-%m-%dT%H:00")
    after = (onset + timedelta(hours=1)).replace(minute=0).strftime("%Y-%m-%dT%H:00")
    with sqlite3.connect(ctx.telemetry.execute("PRAGMA database_list").fetchone()[2]) as db:
        db.executemany("INSERT OR REPLACE INTO price_history VALUES (?,?,?,?)", [
            (before, "apparel", 1, 0.2), (after, "apparel", 1, 0.2),
            (before, "toys", 1, 0.2), (after, "toys", 1.35, 0.2),
        ])
    args = {"start": (onset - timedelta(minutes=45)).isoformat(),
            "end": (onset + timedelta(minutes=45)).isoformat(), "category": "all"}
    result = call_tool("price_promo_history", args, ctx)
    assert result.status == "ok"
    comparisons = result.data["onset_comparisons"]
    assert [row["category"] for row in comparisons] == ["apparel", "toys"]
    assert comparisons[1]["price_change_pct"] == pytest.approx(35)
    assert result.numbers["onset_price_change_pct"] == pytest.approx(35)
    assert all(row["before_hour"] == before and row["after_hour"] == after for row in comparisons)
    scoped = call_tool("price_promo_history", {**args, "category": "toys"}, ctx)
    assert len(scoped.data["onset_comparisons"]) == 1
    assert scoped.data["onset_comparisons"][0]["category"] == "toys"
    early = call_tool("price_promo_history", {**args, "end": (onset + timedelta(minutes=5)).isoformat()}, ctx)
    assert early.data["onset_comparisons"] == []
    with sqlite3.connect(ctx.telemetry.execute("PRAGMA database_list").fetchone()[2]) as db:
        db.execute("DELETE FROM price_history WHERE hour = ? AND category = 'apparel'", (after,))
    incomplete = call_tool("price_promo_history", args, ctx)
    assert incomplete.data["onset_comparisons"] == []  # no all-category claim from partial coverage


def test_latency_histogram_is_approximate_but_ratio_is_real(ctx):
    args = {"category": "apparel", "start": FAULT_START.isoformat(), "end": (FAULT_START + timedelta(minutes=5)).isoformat()}
    result = call_tool("latency_stats", args, ctx)
    assert result.status == "ok", result.reason
    assert result.numbers["p95_ratio"] > 1
    assert "approximate" in result.data["approximate"]


def test_checkout_promo_payment_and_delivery_report_only_observable_facts(ctx):
    args = {"start": FAULT_START.isoformat(), "end": (FAULT_START + timedelta(minutes=5)).isoformat()}
    payment = call_tool("checkout_diagnostics", {**args, "kind": "payment"}, ctx)
    assert payment.status == "ok", payment.reason
    assert "route_failure_pct" not in payment.numbers  # a pooled rate must not masquerade as the primary-route rate
    assert any("route" in limit.lower() for limit in payment.data["limits"])
    promo = call_tool("checkout_diagnostics", {**args, "kind": "promo_codes"}, ctx)
    assert promo.status == "ok", promo.reason
    assert promo.numbers["promo_error_pct"] == 0
    assert any("code" in limit.lower() for limit in promo.data["limits"])
    delivery = call_tool("checkout_diagnostics", {**args, "kind": "delivery_fee"}, ctx)
    assert delivery.status == "ok", delivery.reason
    assert any("fee" in limit.lower() for limit in delivery.data["limits"])
    assert "fee_now" not in delivery.numbers


def test_replay_without_catalog_reports_unavailable(ctx):
    result = call_tool("replay_queries", {}, ctx)
    assert result.status == "no_data" and "catalog" in result.reason


def test_published_timestamp_parser_converts_aware_to_naive_utc():
    assert parse_ts("2026-01-08T12:00:00+00:00") == FAULT_START
