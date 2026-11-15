"""Parity of the backfill with the live path (plan step 3): the same two hours both ways must tell the same story.

The live side goes through the shop's shopper routes with a fake clock; the backfill draws the same shoppers a batch at a
time. They use different random streams, so the numbers differ by chance and the tests allow for it: a slice's rate may differ
by 3.5 pooled standard errors (the plan says 3; with two rates over eleven slices, 3 would fail by chance about one run in
sixteen), mix shares by two points, and the response-time quantiles by 10%. A real divergence (a step the backfill forgets, a
rate it gets wrong) is many standard errors, so it cannot hide behind the allowance.
"""

import asyncio
from datetime import timedelta

import numpy as np
import pytest

from harness import build_crowd, run_for, stop_crowd
from rca.core.clock import FakeClock
from rca.core.spec import load_spec
from rca.shop.world import World
from rca.simulator import behaviour as bh
from rca.simulator.backfill import Backfill, segment_from_world
from rca.telemetry.aggregates import Aggregates
from rca.telemetry.reader import histogram_quantiles
from rca.telemetry.schema import TIMEOUT_BIN

SCALE, HOURS, SETTLE_MINUTES, SE_LIMIT = 0.15, 2, 25, 3.5
BACKFILL_CROWD = 10  # the backfill is cheap, so it runs ten times the crowd: only the live run's chance is left to allow for
DIMENSIONS = {"query": 0, "category": 1, "device": 2}


async def live_run(world, clock) -> Aggregates:
    crowd = await build_crowd(world, clock, SCALE, "parity")
    try:
        await run_for(crowd, HOURS * 60)
        crowd.sim.paused = True  # nobody new; let those under way finish, so every session is complete
        await run_for(crowd, SETTLE_MINUTES)
        return crowd.recorder.aggregates
    finally:
        await stop_crowd(crowd)


@pytest.fixture(scope="module")
def both(tmp_path_factory, small_catalog_path):
    """The live and backfilled aggregates of the same two hours of the same shop, and the spec."""
    spec, results = load_spec(), []
    for way in ("live", "backfill"):
        clock = FakeClock()
        world = World(tmp_path_factory.mktemp(way) / "data", spec, clock, small_catalog_path)
        try:
            if way == "live":
                results.append(asyncio.run(live_run(world, clock)))
            else:
                baseline = bh.build_baseline(spec, world.catalog)
                tracked = bh.tracked_items(spec, world.catalog, baseline)
                sink = Aggregates()
                segment = segment_from_world(world, clock.now(), clock.now() + timedelta(hours=HOURS))
                Backfill(spec, world.catalog, baseline, tracked, SCALE * BACKFILL_CROWD).run([segment], 2024, sink)
                results.append(sink)
        finally:
            world.close()
    return results[0], results[1], spec


def counts(sink, field, dimension=None, value=None):
    """A field summed over the cells where one dimension (`query`, `category` or `device`) has `value`, or over all cells."""
    return sum(c[field] for (_, cell), c in sink.minutes.items() if dimension is None or cell[DIMENSIONS[dimension]] == value)


def slices(spec):
    """Every (dimension, value) the mix is made of: three query types, five categories, three devices."""
    return [(dimension, value) for dimension, values in spec.shop.mix.dimensions().items() for value in values] + [(None, None)]


def pooled_z(live_hits, live_n, back_hits, back_n):
    """How many pooled standard errors apart two proportions are."""
    pooled = (live_hits + back_hits) / (live_n + back_n)
    spread = np.sqrt(pooled * (1 - pooled) * (1 / live_n + 1 / back_n))
    return abs(live_hits / live_n - back_hits / back_n) / spread


def per_session(sink, field):
    return counts(sink, field) / counts(sink, "sess_started")


def mix_share(sink, dimension, value):
    return counts(sink, "sess_started", dimension, value) / counts(sink, "sess_started")


def item_total(sink, field):
    return sum(c[field] for c in sink.items.values())


def test_the_two_runs_are_big_enough_to_mean_something(both):
    live, backfill, _ = both
    assert counts(live, "sess_started") > 8000
    assert counts(backfill, "sess_started") > 5 * counts(live, "sess_started")


@pytest.mark.parametrize(
    ("numerator", "denominator", "name"),
    [
        ("sess_click", "sess_started", "click share"),
        ("sess_atc", "sess_started", "KPI"),
        ("sess_atc", "sess_click", "cart per click"),
    ],
)
def test_each_slice_converts_alike(both, numerator, denominator, name):
    live, backfill, spec = both
    for dimension, value in slices(spec):
        args = (dimension, value)
        z = pooled_z(
            counts(live, numerator, *args),
            counts(live, denominator, *args),
            counts(backfill, numerator, *args),
            counts(backfill, denominator, *args),
        )
        assert z < SE_LIMIT, f"{name} of {dimension}={value} differs by {z:.1f} standard errors"


@pytest.mark.parametrize(
    ("numerator", "denominator", "name"),
    [("ev_checkout_starts", "ev_carts", "checkout start rate"), ("ev_orders", "ev_checkout_starts", "checkout completion rate")],
)
def test_the_checkout_stages_run_at_the_same_rates(both, numerator, denominator, name):
    live, backfill, _ = both
    z = pooled_z(counts(live, numerator), counts(live, denominator), counts(backfill, numerator), counts(backfill, denominator))
    assert z < SE_LIMIT, f"{name} differs by {z:.1f} standard errors"


def assert_alike_per_session(live, backfill, events_field, value):
    """`value(sink)` per session may differ by as many Poisson standard errors of the live count of `events_field` as the other
    tests allow (the backfill, at ten times the crowd, adds almost no noise of its own)."""
    allowed = SE_LIMIT / np.sqrt(counts(live, events_field))
    ratio = value(backfill) / value(live)
    assert abs(ratio - 1) < allowed, (
        f"{events_field}: backfill is {100 * (ratio - 1):+.1f}% of live, the allowance is {100 * allowed:.1f}%"
    )


@pytest.mark.parametrize("field", ["ev_searches", "ev_clicks", "ev_carts"])
def test_searches_clicks_and_carts_per_session_agree(both, field):
    live, backfill, _ = both
    assert_alike_per_session(live, backfill, field, lambda sink: per_session(sink, field))


def test_the_mix_of_who_arrives_agrees_to_two_points(both):
    live, backfill, spec = both
    for dimension, value in slices(spec)[:-1]:
        assert abs(mix_share(live, dimension, value) - mix_share(backfill, dimension, value)) < 0.02, f"{dimension}={value}"


def test_the_response_time_quantiles_agree_to_ten_percent(both):
    live, backfill, spec = both
    timeout = spec.shop.latency.timeout_ms

    def quantiles(sink):
        histogram = [0] * (TIMEOUT_BIN + 1)
        for (_, _, bin_), n in sink.latency.items():
            histogram[bin_] += n
        return histogram_quantiles(histogram, [0.5, 0.95, 0.99], timeout)

    for name, a, b in zip(("p50", "p95", "p99"), quantiles(live), quantiles(backfill), strict=True):
        assert b == pytest.approx(a, rel=0.10), name


@pytest.mark.parametrize(("field", "events"), [("impressions", "ev_searches"), ("clicks", "ev_clicks"), ("carts", "ev_carts")])
def test_the_item_counts_have_the_same_shape(both, field, events):
    live, backfill, _ = both
    assert_alike_per_session(live, backfill, events, lambda sink: item_total(sink, field) / counts(sink, "sess_started"))


def test_timeouts_are_as_rare_in_both(both):
    for sink in both[:2]:
        assert counts(sink, "ev_timeouts") < 0.01 * counts(sink, "ev_searches")
