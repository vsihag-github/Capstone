"""The model the detector is tuned on (plan step 4, section 3): its facts, and that its CUSUM is the live detector's CUSUM."""

from datetime import datetime, timedelta

import numpy as np
import pytest

from rca.core.spec import load_spec
from rca.detector import cusum
from rca.detector import model as m

SPEC = load_spec()
T0 = datetime(2026, 1, 1)


@pytest.fixture(scope="module")
def shop():
    return m.ShopModel(SPEC)


# ------------------------------------------------------------------------------------------ the CUSUM is the same CUSUM
def test_the_vectorised_cusum_gives_exactly_the_alarms_of_the_scalar_one():
    """The tuner's thresholds are only worth anything if its recursion is the live detector's recursion."""
    rng = np.random.default_rng(3)
    lanes, steps, start = 6, 600, 50
    z = rng.normal(0.8, 1.5, size=(lanes, steps))
    valid = rng.random((lanes, steps)) > 0.05  # some buckets with too little data: the sum is left alone
    k, h = np.array([0.5, 1.0, 1.5, 0.7, 1.2, 0.3]), np.array([3.0, 4.0, 5.0, 6.0, 2.5, 8.0])
    alarms, first = m.run_cusum(z, valid, k, h, start=np.full(lanes, start))
    for lane in range(lanes):
        state, count, first_seen = cusum.CusumState(), 0, -1
        for t in range(steps):
            if not valid[lane, t]:
                continue
            step = cusum.update(state, z[lane, t], k[lane], h[lane], T0 + timedelta(minutes=5 * t))
            if step.alarm:
                count += 1
                first_seen = t if (t >= start and first_seen < 0) else first_seen
        assert (alarms[lane], first[lane]) == (count, first_seen), lane
    assert alarms.sum() > 10  # the comparison had something to compare


def test_the_vectorised_shortfall_is_the_scalar_shortfall():
    n, x, p0, n_base = np.array([2778.0]), np.array([200.0]), np.array([0.091]), np.array([233_000.0])
    assert m.shortfall(n, x, p0, n_base)[0] == pytest.approx(cusum.shortfall_z(2778, 200, 0.091, 233_000))


# ------------------------------------------------------------------------------------------------------- the baseline
def test_the_baseline_pools_the_same_hour_of_the_previous_seven_days_and_the_first_week_has_none():
    n = np.full((1, 8 * m.BUCKETS_PER_DAY, 1), 10)  # ten sessions in every bucket
    x = np.full_like(n, 1)  # one with a cart in every bucket
    p0, n_base = m.baselines(n, x)
    assert np.isnan(p0[0, : 7 * 24]).all() and not np.isnan(p0[0, 7 * 24 :]).any()
    assert p0[0, 7 * 24, 0] == pytest.approx(0.1) and n_base[0, 7 * 24, 0] == 7 * 12 * 10  # 84 buckets of 10


def test_a_bad_day_lowers_the_baseline_by_a_seventh_for_a_week_and_is_then_forgotten():
    n = np.full((1, 11 * m.BUCKETS_PER_DAY, 1), 100)
    x = np.full_like(n, 10)
    x[0, 2 * m.BUCKETS_PER_DAY : 3 * m.BUCKETS_PER_DAY] = 0  # the third day has no carts at all
    p0, _ = m.baselines(n, x)
    hour = 5
    for day in range(7, 10):  # days eight to ten still have the bad day among their previous seven
        assert p0[0, day * 24 + hour, 0] == pytest.approx(0.1 * 6 / 7), day
    assert p0[0, 10 * 24 + hour, 0] == pytest.approx(0.1)  # the eleventh day's previous seven no longer include it


# ---------------------------------------------------------------------------------------------------------- the model
def test_a_monitor_covers_the_cells_the_plan_says(shop):
    covered = {mon.name: int(shop.masks[i].sum()) for i, mon in enumerate(shop.monitors)}
    assert covered["all"] == 45 and covered["device:web"] == 15 and covered["category:toys"] == 9 and covered["query:tail"] == 15
    assert len(shop.monitors) == 14


def test_the_model_reproduces_the_shops_scale_bucket_sizes_and_baselines(shop):
    n, x = shop.series(shop.draw(np.random.default_rng(1), np.arange(2 * m.BUCKETS_PER_WEEK)[None, :]))
    sizes = {mon.name: n[0, :, i].mean() for i, mon in enumerate(shop.monitors)}
    assert sizes["all"] == pytest.approx(2778, rel=0.02)  # the plan's table: 2,778 sessions in a bucket
    assert sizes["device:web"] == pytest.approx(1111, rel=0.03) and sizes["category:toys"] == pytest.approx(278, rel=0.04)
    kpi = x[0, :, 0].sum() / n[0, :, 0].sum()
    assert kpi == pytest.approx(SPEC.shop.scale.click_share * SPEC.shop.scale.cart_per_click, abs=0.002)
    stage = {mon.name: x[0, :, i].sum() / n[0, :, i].sum() for i, mon in enumerate(shop.monitors)}
    assert stage["stage:checkout_start"] == pytest.approx(SPEC.shop.scale.checkout_start_share, abs=0.01)
    assert stage["stage:checkout_completion"] == pytest.approx(SPEC.shop.scale.checkout_completion_share, abs=0.01)


def test_the_model_has_the_daily_rhythm_in_traffic(shop):
    buckets = np.arange(14 * m.BUCKETS_PER_DAY)[None, :]
    n, _ = shop.series(shop.draw(np.random.default_rng(2), buckets))
    hour = shop.hour_of_day(buckets[0])
    evening, morning = n[0, :, 0][(hour > 19.5) & (hour < 20.5)].mean(), n[0, :, 0][(hour > 7.5) & (hour < 8.5)].mean()
    assert evening / morning == pytest.approx(1.3 / 0.7, rel=0.08)  # 1 + 0.3 cos at the peak hour against twelve hours before


def test_slices_have_their_own_baselines_not_one_shared_rate(shop):
    n, x = shop.series(shop.draw(np.random.default_rng(1), np.arange(m.BUCKETS_PER_WEEK)[None, :]))
    rate = {mon.name: x[0, :, i].sum() / n[0, :, i].sum() for i, mon in enumerate(shop.monitors)}
    assert rate["device:web"] > rate["device:android"] * 1.5 and rate["query:head"] > rate["query:tail"] * 1.5


def test_a_fault_factor_lowers_the_chance_it_names_and_only_in_the_cells_it_covers(shop):
    buckets = np.arange(m.BUCKETS_PER_DAY)[None, :]
    cells = len(shop.cells)
    apparel = shop.masks[[mon.name for mon in shop.monitors].index("category:apparel")]
    cart = 1 - 0.5 * apparel[None, None, :] * np.ones((1, buckets.shape[1], cells))
    hit, base = shop.draw(np.random.default_rng(4), buckets, cart=cart), shop.draw(np.random.default_rng(4), buckets)
    carts = lambda c, mask: (c.atc @ mask).sum() / (c.sessions @ mask).sum()  # noqa: E731
    assert carts(hit, apparel) < 0.6 * carts(base, apparel)
    assert carts(hit, 1 - apparel) == pytest.approx(carts(base, 1 - apparel), rel=0.05)


# ------------------------------------------------------------------------------------------------- timing of the stages
def test_events_land_in_the_bucket_they_happen_in_a_cart_soon_a_checkout_later_and_an_order_later_still(shop):
    """From the specification's own think times: a share of the events fall into the next bucket, more for the later stages."""
    cart, start, order = shop.lags.cart, shop.lags.start, shop.lags.order
    for kernel in (cart, start, order):
        assert (
            kernel.sum() == pytest.approx(1.0) and kernel[2:].sum() < 0.01
        )  # an event is at most one bucket late, all but never two
    assert (
        cart[1] == pytest.approx(0.07, abs=0.02)
        and start[1] == pytest.approx(0.15, abs=0.03)
        and order[1] == pytest.approx(0.23, abs=0.03)
    )
    assert cart[1] < start[1] < order[1]


def test_each_stage_is_a_thinning_of_the_stage_before_so_an_order_never_outruns_its_checkout(shop):
    counts = shop.draw(np.random.default_rng(6), np.arange(3 * m.BUCKETS_PER_DAY)[None, :])
    carts, starts, orders = (a.sum() for a in (counts.carts, counts.starts, counts.orders))
    assert starts / carts == pytest.approx(SPEC.shop.scale.checkout_start_share, abs=0.01)
    assert orders / starts == pytest.approx(SPEC.shop.scale.checkout_completion_share, abs=0.01)
    assert starts < carts and orders < starts


def test_the_models_stage_scores_wobble_as_much_as_the_simulators_and_alternate_the_same_way(shop):
    """Measured on the simulated history: score spread 1.17 (start) and 2.08 (completion), lag-1 correlation -0.12 and -0.40."""
    n, x = shop.series(shop.draw(np.random.default_rng(1), np.arange(10 * m.BUCKETS_PER_WEEK)[None, :]))
    p0, n_base = m.baselines(n, x)
    z = m.shortfall(n, x, np.repeat(p0, 12, axis=1), np.repeat(n_base, 12, axis=1))[0, 7 * m.BUCKETS_PER_DAY :]
    index = {mon.name: i for i, mon in enumerate(shop.monitors)}
    start, completion = z[:, index["stage:checkout_start"]], z[:, index["stage:checkout_completion"]]
    assert start.std() == pytest.approx(1.17, abs=0.10) and completion.std() == pytest.approx(2.08, abs=0.20)
    assert np.corrcoef(completion[:-1], completion[1:])[0, 1] == pytest.approx(-0.40, abs=0.10)
    assert z[:, index["all"]].std() == pytest.approx(1.0, abs=0.04)  # a KPI count has no such timing: a plain binomial
