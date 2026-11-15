"""The vectorised backfill engine (plan step 3): the same shoppers as the live path, a batch at a time."""

from dataclasses import replace
from datetime import timedelta

import numpy as np
import pytest

from rca.core.constants import CATEGORIES
from rca.core.spec import load_spec
from rca.simulator import behaviour as bh
from rca.simulator.backfill import Backfill, segment_from_world
from rca.telemetry.aggregates import Aggregates
from rca.telemetry.schema import OTHER_ITEMS, TIMEOUT_BIN, hour_key, minute_key

SCALE = 0.1
SEED = 7


@pytest.fixture
def lab(world):
    spec = load_spec()
    baseline = bh.build_baseline(spec, world.catalog)
    tracked = bh.tracked_items(spec, world.catalog, baseline)
    start = world.clock.now()
    return type(
        "Lab",
        (),
        {
            "world": world,
            "spec": spec,
            "baseline": baseline,
            "start": start,
            "engine": Backfill(spec, world.catalog, baseline, tracked, SCALE),
            "segment": lambda self, hours=2: segment_from_world(world, start, start + timedelta(hours=hours)),
        },
    )()


def simulate(lab, segments=None, seed=SEED, engine=None):
    sink = Aggregates()
    snapshots = (engine or lab.engine).run(segments or [lab.segment()], seed, sink)
    return sink, snapshots


def total(sink, field):
    return sum(counts[field] for counts in sink.minutes.values())


def shown_unavailable(sink):
    """The share of the items shown in search results that were out of stock."""
    items = sink.items.values()
    return sum(c["unavailable_impressions"] for c in items) / sum(c["impressions"] for c in items)


def rates(sink):
    sessions = total(sink, "sess_started")
    return {
        "sessions": sessions,
        "click_share": total(sink, "sess_click") / sessions,
        "cart_per_click": total(sink, "sess_atc") / max(total(sink, "sess_click"), 1),
        "timeouts": total(sink, "ev_timeouts") / total(sink, "ev_searches"),
    }


# ----------------------------------------------------------------------------------------------------------------- repeatable
def test_the_same_seed_gives_the_same_tables_and_another_seed_does_not(lab):
    one, _ = simulate(lab)
    two, _ = simulate(lab)
    other, _ = simulate(lab, seed=SEED + 1)
    assert one.minutes == two.minutes and one.latency == two.latency and one.items == two.items
    assert one.minutes != other.minutes


def test_splitting_a_segment_at_an_hour_changes_nothing(lab):
    whole, _ = simulate(lab)
    middle = lab.start + timedelta(hours=1)
    halves, _ = simulate(lab, [replace(lab.segment(), end=middle), replace(lab.segment(), start=middle)])
    assert whole.minutes == halves.minutes and whole.items == halves.items


def test_volume_scale_scales_the_crowd(lab):
    small = Backfill(lab.spec, lab.world.catalog, lab.baseline, [], 0.05)
    big = Backfill(lab.spec, lab.world.catalog, lab.baseline, [], 0.2)
    a, _ = simulate(lab, engine=small)
    b, _ = simulate(lab, engine=big)
    assert total(b, "sess_started") == pytest.approx(4 * total(a, "sess_started"), rel=0.15)


def test_no_crowd_means_no_rows_and_no_error(lab):
    nobody = Backfill(lab.spec, lab.world.catalog, lab.baseline, [], 0.0)
    sink, _ = simulate(lab, engine=nobody)
    assert sink.minutes == {} and sink.latency == {} and sink.items == {}


# --------------------------------------------------------------------------------------------------------------- the funnel
def test_the_funnel_only_narrows_and_the_baseline_rates_come_out_right(lab):
    sink, _ = simulate(lab, [lab.segment(3)])
    assert total(sink, "sess_started") >= total(sink, "sess_click") >= total(sink, "sess_atc") > 0
    assert total(sink, "ev_carts") >= total(sink, "ev_checkout_starts") >= total(sink, "ev_orders") > 0
    got, spec = rates(sink), lab.spec.shop.scale
    assert got["click_share"] == pytest.approx(spec.click_share, abs=0.03)  # about 10,000 sessions: a half point of spread
    assert got["cart_per_click"] == pytest.approx(spec.cart_per_click, abs=0.02)


def test_every_search_lands_in_exactly_one_latency_bin_and_shows_ten_items(lab):
    sink, _ = simulate(lab)
    assert sum(sink.latency.values()) == total(sink, "ev_searches")
    answered = total(sink, "ev_searches") - total(sink, "ev_timeouts")
    assert sum(counts["impressions"] for counts in sink.items.values()) == 10 * answered
    assert sum(n for (_, _, bin_), n in sink.latency.items() if bin_ == TIMEOUT_BIN) == total(sink, "ev_timeouts")


def test_session_counts_are_in_the_minute_the_session_began_and_events_may_spill_past_the_end(lab):
    segment = lab.segment(1)
    sink, _ = simulate(lab, [segment])
    end = minute_key(segment.end)
    assert all(minute < end for (minute, _), counts in sink.minutes.items() if counts["sess_started"])
    spilled = [counts for (minute, _), counts in sink.minutes.items() if minute >= end]
    assert spilled and sum(c["ev_checkout_starts"] + c["ev_orders"] + c["ev_carts"] for c in spilled) > 0  # later steps carry on
    assert sum(c["sess_started"] for c in spilled) == 0


def test_the_daily_rhythm_shows_in_the_arrivals(lab):
    spec = lab.spec.shop.rhythm
    quiet = replace(
        lab.segment(1),
        start=lab.start + timedelta(hours=spec.traffic_peak_hour - 12 + 24 - 24),
        end=lab.start + timedelta(hours=spec.traffic_peak_hour - 11),
    )
    peak = replace(
        lab.segment(1),
        start=lab.start + timedelta(hours=spec.traffic_peak_hour),
        end=lab.start + timedelta(hours=spec.traffic_peak_hour + 1),
    )
    a, _ = simulate(lab, [quiet])
    b, _ = simulate(lab, [peak])
    wanted = spec.traffic_multiplier(spec.traffic_peak_hour + 0.5) / spec.traffic_multiplier(spec.traffic_peak_hour - 11.5)
    assert total(b, "sess_started") / total(a, "sess_started") == pytest.approx(wanted, rel=0.12)


# ---------------------------------------------------------------------------------------------------- hourly snapshots
def test_the_snapshots_cover_every_hour_the_run_touches_with_the_shop_as_it_stood(lab):
    start = lab.start + timedelta(minutes=30)  # a run that begins mid-hour still snapshots that hour
    segment = replace(lab.segment(), start=start, end=start + timedelta(hours=2))
    _, snapshots = simulate(lab, [segment])
    assert [hour for hour, _ in snapshots] == [hour_key(lab.start + timedelta(hours=h)) for h in (0, 1, 2)]
    assert set(snapshots[0][1]) == set(CATEGORIES) and snapshots[0][1] == segment.stats


def test_a_change_of_state_mid_run_changes_the_snapshots_from_that_hour_on(lab):
    middle = lab.start + timedelta(hours=1)
    changed = {c: {**s, "unavailable_share": 0.5} for c, s in lab.segment().stats.items()}
    _, snapshots = simulate(lab, [replace(lab.segment(), end=middle), replace(lab.segment(), start=middle, stats=changed)])
    shares = {hour: stats["home"]["unavailable_share"] for hour, stats in snapshots}
    assert shares[hour_key(lab.start)] < 0.2 and shares[hour_key(middle)] == 0.5


# -------------------------------------------------------------------------------------------- each state leaves its footprint
def test_a_failing_payment_route_stops_orders_and_leaves_the_funnel_above_it_alone(lab):
    good, _ = simulate(lab, [lab.segment(3)])
    bad, _ = simulate(lab, [replace(lab.segment(3), payment_failure=1.0)])
    assert total(bad, "ev_orders") == 0 and total(bad, "ev_payment_failures") > 5
    assert rates(bad)["cart_per_click"] == pytest.approx(rates(good)["cart_per_click"], abs=0.02)
    assert total(bad, "ev_checkout_starts") == pytest.approx(total(good, "ev_checkout_starts"), rel=0.25)


def test_an_ended_promo_code_everyone_uses_shows_as_errors_and_no_orders(lab):
    ended = replace(lab.segment(3), promo_ended=True, promo_order_share=1.0, promo_leave_share=1.0)
    sink, _ = simulate(lab, [ended])
    assert total(sink, "ev_promo_code_errors") == total(sink, "ev_checkout_starts") > 5
    assert total(sink, "ev_orders") == 0


def test_a_slow_search_service_raises_timeouts_and_lowers_the_click_share(lab):
    slowdown = 6.0
    expected = lab.spec.shop.latency.quantiles(slowdown=slowdown)["timeout_share"]  # the specification's own latency model
    good, _ = simulate(lab, [lab.segment(3)])
    slow, _ = simulate(lab, [replace(lab.segment(3), latency_factor=slowdown)])
    assert rates(good)["timeouts"] < 0.01 < expected
    assert rates(slow)["timeouts"] == pytest.approx(expected, abs=0.02)
    assert rates(slow)["click_share"] < 0.8 * rates(good)["click_share"]  # a slow answer is a worse one
    assert rates(slow)["cart_per_click"] == pytest.approx(
        rates(good)["cart_per_click"], abs=0.03
    )  # a latency fault, not a cart one


def test_a_ranking_fault_lowers_the_click_share_and_leaves_cart_per_click_alone(lab):
    spec, world = lab.spec, lab.world
    broken = {c: {**world.settings_for(c), "popularity_weight": 3.0, "title_match_weight": 0.0} for c in CATEGORIES}
    tables = bh.compute_state(
        world.catalog, spec, broken, world.unavailable.copy(), dict(world.price_multiplier), world.promo_discount.copy()
    )
    assert tables.quality.mean() < 0.8 * lab.baseline.state.quality.mean()
    good, _ = simulate(lab, [lab.segment(3)])
    bad, _ = simulate(lab, [segment_from_world(world, lab.start, lab.start + timedelta(hours=3), tables)])
    assert rates(bad)["click_share"] < 0.85 * rates(good)["click_share"]
    assert rates(bad)["cart_per_click"] == pytest.approx(rates(good)["cart_per_click"], abs=0.025)


def test_unavailable_items_lower_cart_per_click_and_leave_clicks_alone(lab):
    spec, world = lab.spec, lab.world
    gone = np.zeros(world.catalog.n_products, dtype=bool)
    gone[np.random.default_rng(3).random(world.catalog.n_products) < 0.4] = True
    settings = {c: world.settings_for(c) for c in CATEGORIES}
    tables = bh.compute_state(world.catalog, spec, settings, gone, dict(world.price_multiplier), world.promo_discount.copy())
    good, _ = simulate(lab, [lab.segment(3)])
    bad, _ = simulate(lab, [segment_from_world(world, lab.start, lab.start + timedelta(hours=3), tables)])
    # the ranker pushes out-of-stock items down, so substitutes fill the top ten: the effect is real but softened
    assert rates(bad)["cart_per_click"] < 0.95 * rates(good)["cart_per_click"]
    assert rates(bad)["click_share"] > 0.85 * rates(good)["click_share"]  # clicks hold (a little less relevant results, no more)
    assert shown_unavailable(bad) > 5 * shown_unavailable(good)  # and the item counts show the unavailable items being shown


def test_a_campaign_changes_the_mix_of_who_arrives(lab):
    mix = lab.spec.shop.campaign_mix(tail_share=0.8, android_share=0.8)
    sink, _ = simulate(lab, [replace(lab.segment(2), mix=mix)])
    tail = sum(c["sess_started"] for (_, cell), c in sink.minutes.items() if cell[0] == "tail")
    android = sum(c["sess_started"] for (_, cell), c in sink.minutes.items() if cell[2] == "android")
    assert tail / total(sink, "sess_started") == pytest.approx(0.8, abs=0.02)
    assert android / total(sink, "sess_started") == pytest.approx(0.8, abs=0.02)
    assert rates(sink)["click_share"] < lab.spec.shop.scale.click_share  # tail and android shoppers click less


def test_a_broken_app_on_one_device_stops_its_carts_but_not_its_clicks(lab):
    factors = {**lab.segment().device_factors, "ios": (1.0, 0.0)}
    sink, _ = simulate(lab, [replace(lab.segment(2), device_factors=factors)])
    by = lambda field, device: sum(c[field] for (_, cell), c in sink.minutes.items() if cell[2] == device)  # noqa: E731
    assert by("sess_atc", "ios") == 0 and by("sess_click", "ios") > 100 and by("sess_atc", "web") > 10


def test_a_dearer_delivery_lowers_checkout_starts_and_leaves_carts_alone(lab):
    good, _ = simulate(lab, [lab.segment(3)])
    dear, _ = simulate(lab, [replace(lab.segment(3), delivery_threshold=1e6, delivery_fee=12.0)])
    start_rate = lambda s: total(s, "ev_checkout_starts") / total(s, "ev_carts")  # noqa: E731
    assert start_rate(dear) < 0.85 * start_rate(good)
    assert rates(dear)["cart_per_click"] == pytest.approx(rates(good)["cart_per_click"], abs=0.02)


def test_items_are_counted_for_the_tracked_ones_and_pooled_for_the_rest(lab):
    sink, _ = simulate(lab)
    items = {item for (_, item) in sink.items}
    assert OTHER_ITEMS in items and len(items) > 100  # the tracked items, and the pool
    assert len(items) <= lab.spec.shop.telemetry.tracked_items + 1
    assert sum(c["clicks"] for c in sink.items.values()) == total(sink, "ev_clicks")
    assert sum(c["carts"] for c in sink.items.values()) == total(sink, "ev_carts")
