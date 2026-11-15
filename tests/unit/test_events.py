"""The storefront's event sink and live funnel: buckets, distinct sessions, the KPI and the provisional label (plan step 2)."""

from datetime import UTC, datetime

import pytest

from rca.core.clock import FakeClock
from rca.shop.events import ADD_TO_CART, ADD_TO_CART_BLOCKED, CLICK, DEMO_USER, SEARCH, EventSink


@pytest.fixture
def clock():
    return FakeClock(datetime(2026, 1, 1, 10, 7, 30, tzinfo=UTC))


@pytest.fixture
def sink(clock):
    return EventSink(clock, bucket_minutes=5)


def test_an_empty_funnel_has_twelve_zero_buckets_and_no_kpi(sink):
    live = sink.funnel_live()
    assert len(live["buckets"]) == 12 and live["bucket_minutes"] == 5
    assert all(b["sessions"] == b["searches"] == b["clicks"] == b["carts"] == 0 and b["kpi"] is None for b in live["buckets"])


def test_the_buckets_are_aligned_and_end_with_the_one_that_holds_now(sink):
    buckets = sink.funnel_live()["buckets"]
    assert buckets[-1]["start"].startswith("2026-01-01T10:05") and buckets[-1]["end"].startswith("2026-01-01T10:10")
    assert buckets[0]["start"].startswith("2026-01-01T09:10")


def test_the_latest_bucket_is_provisional_until_it_is_over(sink, clock):
    assert sink.funnel_live()["latest"]["provisional"] is True
    assert [b["provisional"] for b in sink.funnel_live()["buckets"]].count(True) == 1
    clock.advance(3 * 60)  # 10:10:30: a new bucket has begun
    live = sink.funnel_live()
    assert live["latest"]["start"].startswith("2026-01-01T10:10") and live["latest"]["provisional"] is True
    assert live["buckets"][-2]["provisional"] is False


def test_events_are_counted_in_the_bucket_they_happened_in(sink, clock):
    sink.record("s1", SEARCH, query_id=1)
    sink.record("s1", CLICK, product_id=5)
    sink.record("s1", ADD_TO_CART, product_id=5)
    clock.advance(5 * 60)
    sink.record("s2", SEARCH, query_id=2)
    first, second = sink.funnel_live()["buckets"][-2:]
    assert (first["sessions"], first["searches"], first["clicks"], first["carts"], first["kpi"]) == (1, 1, 1, 1, 1.0)
    assert (second["sessions"], second["searches"], second["carts"], second["kpi"]) == (1, 1, 0, 0.0)


def test_sessions_are_distinct_and_the_kpi_is_carts_per_searching_session(sink):
    for session in ("a", "b", "c", "d"):
        sink.record(session, SEARCH)
    sink.record("a", SEARCH)  # a second search by the same session
    sink.record("a", ADD_TO_CART)
    sink.record("b", ADD_TO_CART)
    sink.record("a", ADD_TO_CART)  # a second cart by the same session
    latest = sink.funnel_live()["latest"]
    assert latest["sessions"] == 4 and latest["searches"] == 5 and latest["carts"] == 3
    assert latest["kpi"] == pytest.approx(0.5)  # 2 of the 4 searching sessions added to the cart


def test_a_blocked_add_to_cart_is_not_a_cart(sink):
    sink.record("a", SEARCH)
    sink.record("a", ADD_TO_CART_BLOCKED)
    latest = sink.funnel_live()["latest"]
    assert latest["carts"] == 0 and latest["kpi"] == 0.0


def test_an_event_carries_its_source_session_and_time(sink, clock):
    event = sink.record("s1", CLICK, product_id=9, query_id=3, position=2)
    assert (event.session_id, event.source, event.ts, event.device) == ("s1", DEMO_USER, clock.now(), "web")
    assert sink.events() == [event]


def test_the_sink_keeps_only_the_newest_events(clock):
    small = EventSink(clock, 5, max_events=3)
    for n in range(5):
        small.record(f"s{n}", SEARCH)
    assert [e.session_id for e in small.events()] == ["s2", "s3", "s4"]
