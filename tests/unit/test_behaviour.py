"""The behaviour rules (plan step 3): each rule on its own, and the baseline solved from the specification."""

import numpy as np
import pytest

from rca.core.ranking import Catalog
from rca.core.spec import get_spec
from rca.simulator import behaviour as bh

spec = get_spec()
B = spec.shop.behaviour
TIMEOUT = spec.shop.latency.timeout_ms


# ------------------------------------------------------------------------------------------------------------------ the rules
def test_patience_is_one_up_to_the_free_limit_then_falls_and_a_timeout_is_zero():
    assert bh.patience(B.patience_free_ms, B, TIMEOUT) == 1.0
    assert bh.patience(B.patience_free_ms + B.patience_scale_ms, B, TIMEOUT) == pytest.approx(np.exp(-1))
    assert bh.patience(TIMEOUT, B, TIMEOUT) == 0.0
    assert bh.patience(TIMEOUT + 1, B, TIMEOUT) == 0.0


def test_patience_takes_an_array_or_a_number_and_answers_in_kind():
    assert isinstance(bh.patience(100, B, TIMEOUT), float)
    assert bh.patience(np.array([100, 5000]), B, TIMEOUT).tolist() == [1.0, 0.0]


def test_relevance_factor_falls_with_quality_and_is_capped():
    assert bh.relevance_factor(0.5, 1.0, B) == pytest.approx(0.5**B.relevance_exponent)
    assert bh.relevance_factor(1.0, 1.0, B) == 1.0
    assert bh.relevance_factor(9.0, 1.0, B) == B.relevance_cap
    assert bh.relevance_factor(0.0, 0.0, B) <= B.relevance_cap  # no baseline quality: no division by zero


def test_price_factor_rises_with_a_promotion_and_falls_with_a_price_rise():
    assert bh.price_factor(1.0, B) == 1.0
    assert bh.price_factor(0.8, B) > 1.0 > bh.price_factor(1.2, B)
    assert bh.price_factor(0.5, B) == pytest.approx(2**B.price_elasticity)


def test_position_weights_sum_to_one_and_favour_the_top():
    weights = bh.position_weights(B)
    assert weights.sum() == pytest.approx(1.0)
    assert np.all(np.diff(weights) < 0)
    assert weights[0] / weights[1] == pytest.approx(2**B.position_bias_exponent)


def test_searches_per_session_average_what_the_specification_says():
    assert bh.search_count_pmf(B).sum() == pytest.approx(1.0)
    assert bh.mean_searches(B) == pytest.approx(spec.shop.scale.searches_per_session, abs=0.01)
    counts = bh.draw_search_counts(np.random.default_rng(1), 200_000, B)
    assert counts.min() == 1 and counts.max() == B.max_searches
    assert counts.mean() == pytest.approx(bh.mean_searches(B), abs=0.01)


def test_think_times_are_lognormal_around_the_median():
    waits = bh.think_seconds(np.random.default_rng(2), B.think_search_to_click_s, B, size=100_000)
    assert np.median(waits) == pytest.approx(B.think_search_to_click_s, rel=0.02)
    assert waits.min() > 0 and waits.max() > 2 * B.think_search_to_click_s  # a tail, not a constant
    assert isinstance(bh.think_seconds(np.random.default_rng(2), 5.0, B), float)


def test_the_solver_finds_the_per_search_chance_for_a_session_share():
    pmf = bh.search_count_pmf(B)
    targets = np.array([0.02, 0.3, 0.65, 0.95])
    chances = bh.solve_per_search(targets, pmf)
    assert bh.session_share(chances, pmf) == pytest.approx(targets, abs=1e-9)
    assert np.all(chances < targets)  # a shopper who searches again has more than one go


def test_a_session_share_of_one_search_is_the_chance_itself():
    assert bh.session_share(0.4, np.array([1.0])) == pytest.approx(0.4)


def test_abandonment_makes_the_baseline_completion_share_come_out_right():
    scale = spec.shop.scale
    completion = (1 - bh.abandonment_probability(spec)) * (1 - scale.payment_failure_share)
    assert completion == pytest.approx(scale.checkout_completion_share)


def test_a_dearer_delivery_lowers_the_chance_to_start_checkout():
    cheap = bh.checkout_start_chance(0.55, 0.0, 40.0, 1.0, 1.0)
    dear = bh.checkout_start_chance(0.55, 12.0, 40.0, 1.0, 1.0)
    assert cheap == pytest.approx(0.55) and dear < cheap
    assert bh.checkout_start_chance(0.9, 0.0, 40.0, 1.0, 0.5) == 1.0  # never above one


# ------------------------------------------------------------------------------------------------------------ the baseline
@pytest.fixture(scope="module")
def baseline(real_catalog_path):
    return bh.build_baseline(spec, Catalog(real_catalog_path))


def test_the_baseline_reproduces_every_cell_of_the_specification(baseline):
    rates = spec.shop.cell_rates()
    for cell in spec.shop.cells():
        click = bh.session_share(baseline.click_base[cell], baseline.pmf)
        cart_sessions = bh.session_share(baseline.click_base[cell] * baseline.cart_base[cell], baseline.pmf)
        assert click == pytest.approx(rates[cell][0], abs=1e-6)
        assert cart_sessions / click == pytest.approx(rates[cell][1], abs=1e-6)


def test_the_baseline_has_a_normaliser_for_every_group_and_none_is_zero(baseline):
    assert set(baseline.cart_mult_mean) == {(t, c) for t in spec.shop.mix.query for c in spec.shop.mix.category}
    assert min(baseline.cart_mult_mean.values()) > 0
    assert 0.9 < baseline.patience_mean <= 1.0  # ordinary slowness costs a few percent of clicks
    assert 0 < baseline.checkout_normaliser <= 1.0


def test_at_baseline_the_chances_are_the_cells_own(baseline):
    cell = ("head", "home", "web")
    assert baseline.click_chance(cell, 1.0, baseline.patience_mean) == pytest.approx(baseline.click_base[cell])
    mean = baseline.cart_mult_mean["head", "home"]
    assert baseline.cart_chance(cell, mean) == pytest.approx(baseline.cart_base[cell])


def test_chances_never_pass_one(baseline):
    cell = max(baseline.click_base, key=baseline.click_base.get)
    assert baseline.click_chance(cell, spec.shop.behaviour.relevance_cap, 1.0) <= 1.0
    assert baseline.cart_chance(cell, 1e6) <= 1.0


def test_the_state_tables_describe_ten_results_per_query(baseline, real_catalog_path):
    state = baseline.state
    queries = len(Catalog(real_catalog_path).query_ids)
    assert state.rows.shape == (queries, bh.TOP) and state.quality.shape == (queries,)
    assert 0.5 < state.quality.mean() <= 1.0
    cumulative = state.item_given_cart()
    assert cumulative.shape == (queries, bh.TOP)
    assert np.allclose(cumulative[state.cart_mult > 0, -1], 1.0)  # given a cart, the item is one of the ten
    assert np.all(np.diff(cumulative, axis=1) >= 0)


def test_unavailable_items_cannot_be_carted_and_a_promotion_lifts_the_chance(real_catalog_path):
    catalog = Catalog(real_catalog_path)
    settings, unavailable, multiplier, promo = bh.baseline_world(spec, catalog)
    base = bh.compute_state(catalog, spec, settings, unavailable, multiplier, promo)
    cheaper = bh.compute_state(catalog, spec, settings, unavailable, dict.fromkeys(multiplier, 0.8), promo)
    assert cheaper.cart_mult.mean() > base.cart_mult.mean()
    gone = bh.compute_state(catalog, spec, settings, np.ones_like(unavailable), multiplier, promo)
    assert gone.cart_mult.max() == 0.0 and not gone.available.any()
