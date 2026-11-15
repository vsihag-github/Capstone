"""The telemetry recorder (plan step 3): what it counts, under which minute and cell, and what it writes."""

import sqlite3
from datetime import timedelta

import pytest

from rca.shop.recorder import Recorder
from rca.shop.search import Hit, SearchResponse
from rca.telemetry.changelog import QUIRK_INVENTORY_GAP
from rca.telemetry.schema import OTHER_ITEMS, TIMEOUT_BIN, hour_key, minute_key

DEVICE = "ios"


@pytest.fixture
def recorder(world):
    return Recorder(world, tracked=[int(world.catalog.product_ids[0])])


@pytest.fixture
def query(world):
    """(query id, its cell) of the first query of the catalog."""
    catalog = world.catalog
    return int(catalog.query_ids[0]), (catalog.query_type[0], catalog.query_category[0], DEVICE)


def response(world, query_id, tracked_available=True, elapsed_ms=140.0):
    """Ten results: the first is the tracked product (maybe unavailable), the rest are other products, one of them unavailable."""
    ids = [int(p) for p in world.catalog.product_ids[:10]]
    hits = [Hit(pid, f"item {pid}", 10.0, False, tracked_available if i == 0 else i != 9, i + 1) for i, pid in enumerate(ids)]
    return SearchResponse(query_id, "home", hits, elapsed_ms, 0.7)


def totals(recorder, field):
    return sum(counts[field] for counts in recorder.aggregates.minutes.values())


def at(world, minute_offset=0):
    return world.clock.now() + timedelta(minutes=minute_offset)


def test_the_first_search_starts_a_session_under_the_minute_and_cell_of_that_search(recorder, world, query):
    query_id, cell = query
    recorder.search("s1", query_id, DEVICE, response(world, query_id))
    recorder.search("s1", query_id, DEVICE, response(world, query_id))  # a second search: a search, not a new session
    counts = recorder.aggregates.minutes[minute_key(world.clock.now()), cell]
    assert counts["sess_started"] == 1 and counts["ev_searches"] == 2


def test_a_session_is_counted_once_as_clicking_and_once_as_carting_under_its_first_minute(recorder, world, query):
    query_id, cell = query
    first = minute_key(world.clock.now())
    recorder.search("s1", query_id, DEVICE, response(world, query_id))
    later = at(world, 3)  # three minutes on, still inside the window
    for _ in range(2):
        recorder.click("s1", 5, now=later)
        recorder.cart("s1", 5, now=later)
    session_row = recorder.aggregates.minutes[first, cell]
    assert session_row["sess_click"] == 1 and session_row["sess_atc"] == 1  # once each, at the minute the session began
    event_row = recorder.aggregates.minutes[minute_key(later), cell]
    assert event_row["ev_clicks"] == 2 and event_row["ev_carts"] == 2  # but every event, at the minute it happened


def test_after_the_window_an_event_still_counts_but_the_session_no_longer_does(recorder, world, query):
    query_id, cell = query
    recorder.search("s1", query_id, DEVICE, response(world, query_id))
    late = at(world, 5) + timedelta(seconds=1)  # past W = 5 minutes
    recorder.click("s1", 5, now=late)
    assert recorder.aggregates.minutes[minute_key(world.clock.now()), cell]["sess_click"] == 0
    assert recorder.aggregates.minutes[minute_key(late), cell]["ev_clicks"] == 1


def test_a_click_with_no_search_before_it_is_not_counted(recorder):
    recorder.click("nobody", 5)
    recorder.cart("nobody", 5)
    recorder.checkout_start("nobody")
    assert recorder.aggregates.minutes == {}


def test_the_stage_events_after_the_cart_are_counted_by_the_minute_they_happen(recorder, world, query):
    query_id, cell = query
    recorder.search("s1", query_id, DEVICE, response(world, query_id))
    later = at(world, 20)  # long after the window: these are event-attributed, so they still count
    recorder.checkout_start("s1", now=later)
    recorder.promo_code_error("s1", now=later)
    recorder.order("s1", now=later)
    recorder.payment_failure("s1", now=later)
    row = recorder.aggregates.minutes[minute_key(later), cell]
    assert (row["ev_checkout_starts"], row["ev_promo_code_errors"], row["ev_orders"], row["ev_payment_failures"]) == (1, 1, 1, 1)


def test_a_timeout_is_counted_with_the_timeout_latency_bin_and_always_logged(recorder, world, query):
    query_id, cell = query
    recorder.search("s1", query_id, DEVICE, None)
    row = recorder.aggregates.minutes[minute_key(world.clock.now()), cell]
    assert row["ev_timeouts"] == 1 and row["ev_searches"] == 1 and row["sess_started"] == 1
    assert list(recorder.aggregates.latency.items())[0][0][2] == TIMEOUT_BIN
    assert recorder._logs[0][1] == "ERROR"


def test_the_response_time_goes_into_the_histogram_of_the_queries_category(recorder, world, query):
    query_id, _ = query
    recorder.search("s1", query_id, DEVICE, response(world, query_id, elapsed_ms=150))
    ((minute, category, bin_), n) = next(iter(recorder.aggregates.latency.items()))
    assert category == world.catalog.query_category[0] and 0 <= bin_ < TIMEOUT_BIN and n == 1


def test_impressions_are_counted_for_tracked_items_and_pooled_for_the_rest(recorder, world, query):
    query_id, _ = query
    hour, tracked = hour_key(world.clock.now()), int(world.catalog.product_ids[0])
    recorder.search("s1", query_id, DEVICE, response(world, query_id, tracked_available=False))
    assert recorder.aggregates.items[hour, tracked]["impressions"] == 1
    assert recorder.aggregates.items[hour, tracked]["unavailable_impressions"] == 1
    assert recorder.aggregates.items[hour, OTHER_ITEMS]["impressions"] == 9  # the other nine
    assert recorder.aggregates.items[hour, OTHER_ITEMS]["unavailable_impressions"] == 1  # the tenth was out of stock


def test_clicks_and_carts_on_items_are_counted_per_item(recorder, world, query):
    query_id, _ = query
    hour, tracked = hour_key(world.clock.now()), int(world.catalog.product_ids[0])
    recorder.search("s1", query_id, DEVICE, response(world, query_id))
    recorder.click("s1", tracked)
    recorder.cart("s1", tracked)
    recorder.click("s1", 987654)
    assert recorder.aggregates.items[hour, tracked]["clicks"] == 1 and recorder.aggregates.items[hour, tracked]["carts"] == 1
    assert recorder.aggregates.items[hour, OTHER_ITEMS]["clicks"] == 1


def test_flush_writes_the_counts_and_forgets_old_minutes_and_idle_sessions(recorder, world, query):
    query_id, _ = query
    recorder.search("s1", query_id, DEVICE, response(world, query_id))
    assert recorder.flush() == []
    db = sqlite3.connect(world.telemetry.path)
    assert db.execute("SELECT SUM(sess_started), SUM(ev_searches) FROM minute_agg").fetchone() == (1, 1)
    world.clock.advance(60 * (recorder.cfg.session_idle_minutes + 1))
    assert recorder.flush() == ["s1"] and recorder.sessions == {}  # idle for too long: forgotten, and reported so carts can go
    assert recorder.aggregates.minutes == {}  # the minute is written and can no longer change
    assert db.execute("SELECT SUM(sess_started) FROM minute_agg").fetchone() == (1,)  # forgetting does not erase it from the file
    db.close()


def test_a_session_that_has_been_idle_too_long_starts_afresh_on_its_next_search(recorder, world, query):
    query_id, cell = query
    recorder.search("s1", query_id, DEVICE, response(world, query_id))
    later = at(world, recorder.cfg.session_idle_minutes + 1)
    recorder.search("s1", query_id, DEVICE, response(world, query_id), now=later)
    assert recorder.aggregates.minutes[minute_key(later), cell]["sess_started"] == 1


def test_after_a_restart_the_new_recorder_carries_on_counting_the_same_minute(world, query):
    query_id, cell = query
    first = Recorder(world, tracked=[])
    first.search("s1", query_id, DEVICE, response(world, query_id))
    first.flush()
    second = Recorder(world, tracked=[])  # the world came back up inside the same minute
    second.search("s2", query_id, DEVICE, response(world, query_id))
    second.flush()
    db = sqlite3.connect(world.telemetry.path)
    assert db.execute("SELECT SUM(sess_started), SUM(ev_searches) FROM minute_agg").fetchone() == (2, 2)
    db.close()


def test_one_request_in_n_is_logged_and_every_error_up_to_the_cap_each_minute(recorder, world, query):
    query_id, _ = query
    for n in range(recorder.cfg.log_sample_every * 2):
        recorder.search(f"s{n}", query_id, DEVICE, response(world, query_id))
    assert [row[1] for row in recorder._logs] == ["INFO", "INFO"]
    recorder._logs.clear()
    for _ in range(recorder.cfg.log_errors_per_minute + 15):
        recorder.search("t", query_id, DEVICE, None)
    assert len(recorder._logs) == recorder.cfg.log_errors_per_minute  # the rest of the minute's errors are counted, not logged
    world.clock.advance(60)
    recorder.search("t", query_id, DEVICE, None)
    assert len(recorder._logs) == recorder.cfg.log_errors_per_minute + 1  # a new minute, a fresh allowance


def test_flush_also_writes_the_log_samples(recorder, world, query):
    query_id, _ = query
    recorder.search("s1", query_id, DEVICE, None)
    recorder.flush()
    db = sqlite3.connect(world.telemetry.path)
    assert db.execute("SELECT level, service FROM logs_sample").fetchall() == [("ERROR", "search")]
    assert recorder._logs == []
    db.close()


def test_the_hourly_snapshot_is_written_once_an_hour(recorder, world):
    recorder.flush()
    recorder.flush()
    db = sqlite3.connect(world.telemetry.path)
    assert db.execute("SELECT COUNT(*) FROM availability_hourly").fetchone() == (5,)  # one row per category
    assert db.execute("SELECT COUNT(*) FROM price_history").fetchone() == (5,)
    world.clock.advance(3600)
    recorder.flush()
    assert db.execute("SELECT COUNT(DISTINCT hour) FROM availability_hourly").fetchone() == (2,)
    db.close()


def test_the_snapshot_holds_the_shops_numbers(recorder, world):
    recorder.flush()
    db = sqlite3.connect(world.telemetry.path)
    share, total = db.execute("SELECT unavailable_share, items_total FROM availability_hourly WHERE category = 'home'").fetchone()
    assert total == 300 and share == pytest.approx(world.unavailable_share("home"))
    index, promo = db.execute("SELECT price_index, promo_share FROM price_history WHERE category = 'home'").fetchone()
    assert 0.8 < index <= 1.0 and 0 < promo < 0.5  # promotions pull the index a little under 1
    db.close()


def test_an_inventory_gap_leaves_out_the_availability_row_but_not_the_prices(recorder, world):
    world.telemetry.add_quirk(
        QUIRK_INVENTORY_GAP, world.clock.now() - timedelta(minutes=1), world.clock.now() + timedelta(hours=1)
    )
    recorder.flush()
    db = sqlite3.connect(world.telemetry.path)
    assert db.execute("SELECT COUNT(*) FROM availability_hourly").fetchone() == (0,)
    assert db.execute("SELECT COUNT(*) FROM price_history").fetchone() == (5,)
    db.close()
