"""Exact-value tests of the funnel tools on the hand-made database (plan step 5). Every expected number is worked out by hand in
tests/tools_fixture.py: apparel's carts are halved from 12:00 to 15:00, nothing else moves."""

from datetime import datetime, timedelta

import pytest

from rca.tools import call_tool
from tools_fixture import AS_OF, SHIFT_A, SHIFT_B, TODAY, build, context


def hours(first: float, last: float) -> dict:
    return {"start": (TODAY + timedelta(hours=first)).isoformat(), "end": (TODAY + timedelta(hours=last)).isoformat()}


@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    return build(tmp_path_factory.mktemp("hand-made"))


@pytest.fixture(scope="module")
def shifted(tmp_path_factory):
    return build(tmp_path_factory.mktemp("shifted"), SHIFT_A, SHIFT_B)


@pytest.fixture
def ctx(folder):
    return context(folder)


# ---------------------------------------------------------------------------------------------------------- kpi_timeseries
def test_kpi_of_apparel_in_the_fault_hour_is_exactly_half_its_baseline(ctx):
    evidence = call_tool("kpi_timeseries", {"slice": "category:apparel", **hours(12, 13)}, ctx)
    assert evidence.status == "ok" and not evidence.provisional
    assert evidence.numbers["kpi_window"] == 0.05 and evidence.numbers["kpi_baseline"] == 0.1
    assert evidence.numbers["kpi_change_pct"] == 50.0 and evidence.numbers["sessions"] == 6000 and evidence.n_sessions == 6000
    assert evidence.numbers["kpi_p_value"] < 1e-9
    assert len(evidence.data["buckets"]) == 12 and all(b["final"] and b["value"] == 0.05 for b in evidence.data["buckets"])


def test_the_onset_is_the_detectors_own_back_track(ctx):
    evidence = call_tool("kpi_timeseries", {"slice": "category:apparel", **hours(11, 15)}, ctx)
    assert evidence.data["onset_estimate"] == "2026-01-08T12:00"  # the first bucket of the run of shortfalls
    assert evidence.numbers["onset_minutes_before_end"] == 180


def test_the_whole_shop_fell_a_quarter(ctx):
    evidence = call_tool("kpi_timeseries", {"slice": "all", **hours(12, 13)}, ctx)
    assert evidence.numbers["kpi_change_pct"] == 25.0 and evidence.numbers["kpi_window"] == 0.05  # 15 of 300 against 20 of 300


def test_a_slice_that_did_not_fall_shows_no_change(ctx):
    evidence = call_tool("kpi_timeseries", {"slice": "category:toys", **hours(12, 13)}, ctx)
    assert evidence.numbers["kpi_change_pct"] == 0.0 and 0.4 < evidence.numbers["kpi_p_value"] < 0.6


def test_a_bucket_that_is_not_final_is_never_used_for_a_statistic(folder):
    early = context(folder, as_of=TODAY + timedelta(hours=12, minutes=7))  # the 12:00 bucket settles at 12:10
    evidence = call_tool("kpi_timeseries", {"slice": "category:apparel", **hours(12, 12.0834)}, early)
    assert evidence.status == "no_data" and evidence.provisional and "settling" in evidence.reason
    assert evidence.data["buckets"][0]["final"] is False  # still shown, for the chart
    settled = call_tool(
        "kpi_timeseries",
        {"slice": "category:apparel", **hours(12, 12.0834)},
        context(folder, TODAY + timedelta(hours=12, minutes=10)),
    )
    assert settled.status == "ok" and settled.numbers["sessions"] == 500


def test_a_stage_monitor_slice_gives_the_stage_rate(ctx):
    evidence = call_tool("kpi_timeseries", {"slice": "stage:checkout_completion", **hours(12, 13)}, ctx)
    assert evidence.numbers["checkout_completion_window"] == 0.8 and evidence.numbers["checkout_completion_change_pct"] == 0.0


# ---------------------------------------------------------------------------------------------------------- funnel_compare
def test_funnel_compare_shows_cart_per_click_halved_and_everything_else_flat(ctx):
    n = call_tool("funnel_compare", {"slice": "category:apparel", **hours(12, 13)}, ctx).numbers
    assert (n["click_share"], n["click_share_base"], n["click_share_change_pct"]) == (0.4, 0.4, 0.0)
    assert (n["cart_per_click"], n["cart_per_click_base"], n["cart_per_click_change_pct"]) == (0.125, 0.25, 50.0)
    assert n["cart_per_click_p_value"] < 1e-9 and n["click_share_p_value"] == 0.5
    assert (n["checkout_start_rate"], n["checkout_start_change_pct"]) == (0.5, 0.0)
    assert (n["checkout_completion_rate"], n["checkout_completion_change_pct"]) == (0.8, 0.0)
    assert n["searches_per_session"] == 1.5 and n["searches_per_session_change_pct"] == 0.0


def test_funnel_compare_reports_the_sessions_it_looked_at(ctx):
    evidence = call_tool("funnel_compare", {"slice": "category:apparel", **hours(12, 13)}, ctx)
    assert evidence.n_sessions == 6000 and evidence.status == "ok" and "cart per click down 50.0%" in evidence.summary


def test_a_rate_with_too_little_data_is_left_out_and_never_zero(ctx):
    evidence = call_tool("funnel_compare", {"slice": "category:apparel", **hours(12, 12.0834)}, ctx)  # 500 sessions, 100 carts
    assert "checkout_start_rate" in evidence.numbers  # 100 carts is enough
    thin = call_tool("funnel_compare", {"slice": "category:home", **hours(12, 13)}, ctx)  # no traffic at all
    assert thin.status in ("no_data", "insufficient_data") and not thin.numbers


# ---------------------------------------------------------------------------------------------------------- segment_breakdown
def test_the_drop_is_concentrated_in_apparel(ctx):
    evidence = call_tool("segment_breakdown", {"dimension": "category", **hours(12, 13)}, ctx)
    assert evidence.status == "ok" and evidence.data["concentrated"] == "apparel"
    n = evidence.numbers
    assert n["max_segment_fall_pct"] == 50.0 and n["max_segment_share_pct"] == 100.0 and n["max_segment_fall_p_value"] < 1e-9
    assert n["n_segments"] == 2 and n["n_skipped"] == 3  # home, beauty and electronics have no traffic
    rows = {r["value"]: r for r in evidence.data["segments"]}
    assert rows["apparel"]["traffic_share_pct"] == pytest.approx(100 / 3) and rows["toys"]["change_pct"] == 0.0


def test_a_stage_can_be_broken_down_instead_of_the_kpi(ctx):
    evidence = call_tool("segment_breakdown", {"dimension": "category", "stage": "checkout_start", **hours(12, 13)}, ctx)
    assert (
        evidence.numbers["max_segment_fall_pct"] == 0.0 and evidence.data["concentrated"] is None
    )  # starts per cart did not move


def test_when_one_value_holds_all_the_traffic_it_holds_all_the_shortfall(ctx):
    evidence = call_tool("segment_breakdown", {"dimension": "device", **hours(12, 13)}, ctx)
    assert evidence.data["concentrated"] == "web" and evidence.numbers["max_segment_fall_pct"] == 25.0


# ---------------------------------------------------------------------------------------------------------- mix_vs_rate
def test_a_conversion_fault_is_all_rate_and_no_mix(ctx):
    evidence = call_tool("mix_vs_rate", {"dimension": "cells", **hours(12, 13)}, ctx)
    n = evidence.numbers
    assert abs(n["mix_share_pct"]) < 1e-9 and n["rate_share_pct"] == 100.0
    assert (
        n["kpi_base"] == pytest.approx(1 / 15, rel=1e-3) and n["kpi_now"] == 0.05 and n["n_skipped"] == 43
    )  # 45 cells, 2 with traffic


def test_a_shift_of_traffic_with_unchanged_rates_is_all_mix_and_the_two_add_up(shifted):
    evidence = call_tool("mix_vs_rate", {"dimension": "category", **hours(12, 13)}, context(shifted))
    n = evidence.numbers
    assert n["mix_share_pct"] == pytest.approx(100.0, abs=0.01) and abs(n["rate_share_pct"]) < 0.01
    assert n["total_change"] == pytest.approx(-1 / 150, rel=1e-3)  # from 6.667% to 6.000%
    assert n["mix_effect"] + n["rate_effect"] == pytest.approx(n["total_change"], rel=1e-3)  # they add up


def test_a_window_where_nothing_moved_gives_no_split(ctx):
    evidence = call_tool("mix_vs_rate", {"dimension": "category", **hours(9, 10)}, ctx)
    assert (
        evidence.status == "insufficient_data"
        and "too little to split" in evidence.reason
        and "mix_share_pct" not in evidence.numbers
    )


# ---------------------------------------------------------------------------------------------------------- determinism
def test_two_identical_calls_give_identical_records(ctx):
    arguments = {"slice": "category:apparel", **hours(11, 15)}
    for name in ("kpi_timeseries", "funnel_compare"):
        assert call_tool(name, arguments, ctx) == call_tool(name, arguments, ctx)
    segments = {"dimension": "category", **hours(12, 13)}
    assert call_tool("segment_breakdown", segments, ctx) == call_tool("segment_breakdown", segments, ctx)


def test_the_as_of_time_is_in_the_record(ctx):
    assert call_tool("kpi_timeseries", hours(12, 13), ctx).as_of == AS_OF.isoformat(timespec="seconds")
    assert isinstance(AS_OF, datetime)
