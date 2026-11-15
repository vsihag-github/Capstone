"""The ranking engine: deterministic, every term of the score does what it says, ties go to the lower product id (plan step 2)."""

import numpy as np
import pytest

from rca.core.constants import CATEGORIES
from rca.core.ranking import TOP_N, Catalog, quality, rank
from rca.core.spec import load_spec

ZERO = {
    "title_match_weight": 0.0,
    "attribute_match_weight": 0.0,
    "popularity_weight": 0.0,
    "freshness_weight": 0.0,
    "price_penalty": 0.0,
    "oos_demotion": 0.0,
    **{f"category_boost_{c}": 0.0 for c in CATEGORIES},
}


@pytest.fixture(scope="module")
def catalog(small_catalog_path):
    return Catalog(small_catalog_path)


@pytest.fixture(scope="module")
def normal():
    return load_spec().ranker.normal()


@pytest.fixture
def none_unavailable(catalog):
    return np.zeros(catalog.n_products, dtype=bool)


def query_id(catalog, text="sofa"):
    return catalog.query_ids[catalog.query_text.index(text)] if text in catalog.query_text else catalog.query_ids[0]


def test_the_same_inputs_give_the_same_list(catalog, normal, none_unavailable):
    first = rank(catalog, query_id(catalog), normal, none_unavailable)
    again = rank(catalog, query_id(catalog), normal, none_unavailable)
    assert first.products.tolist() == again.products.tolist() and first.scores.tolist() == again.scores.tolist()


def test_a_freshly_loaded_catalog_gives_the_same_list(catalog, normal, none_unavailable, small_catalog_path):
    other = Catalog(small_catalog_path)
    for q in catalog.query_ids[:20]:
        assert (
            rank(catalog, q, normal, none_unavailable).products.tolist()
            == rank(other, q, normal, none_unavailable).products.tolist()
        )


def test_it_returns_ten_results_best_first(catalog, normal, none_unavailable):
    results = rank(catalog, query_id(catalog), normal, none_unavailable)
    assert len(results.products) == TOP_N and list(results.scores) == sorted(results.scores, reverse=True)


def test_equal_scores_go_to_the_lower_product_id(catalog, none_unavailable):
    row = catalog.query_row[query_id(catalog)]
    results = rank(catalog, query_id(catalog), ZERO, none_unavailable)
    lowest = sorted(catalog.product_ids[catalog.cand_product[row]])[:TOP_N]
    assert list(catalog.product_ids[results.products]) == lowest


def test_the_title_match_weight_puts_the_best_title_matches_first(catalog, none_unavailable):
    q = catalog.query_ids[100]
    row = catalog.query_row[q]
    results = rank(catalog, q, {**ZERO, "title_match_weight": 5.0}, none_unavailable)
    assert catalog.title_match[row].max() in {
        catalog.title_match[row][list(catalog.cand_product[row]).index(p)] for p in results.products
    }


def test_the_popularity_weight_puts_the_most_popular_first(catalog, none_unavailable):
    q = catalog.query_ids[100]
    row = catalog.query_row[q]
    results = rank(catalog, q, {**ZERO, "popularity_weight": 5.0}, none_unavailable)
    assert results.products[0] == catalog.cand_product[row][np.argmax(catalog.popularity[catalog.cand_product[row]])]


def test_the_freshness_weight_puts_the_newest_first(catalog, none_unavailable):
    q = catalog.query_ids[100]
    row = catalog.query_row[q]
    results = rank(catalog, q, {**ZERO, "freshness_weight": 5.0}, none_unavailable)
    assert results.products[0] == catalog.cand_product[row][np.argmax(catalog.freshness[catalog.cand_product[row]])]


def test_the_price_penalty_puts_the_cheapest_first(catalog, none_unavailable):
    q = catalog.query_ids[100]
    row = catalog.query_row[q]
    results = rank(catalog, q, {**ZERO, "price_penalty": 5.0}, none_unavailable)
    assert results.products[0] == catalog.cand_product[row][np.argmin(catalog.price_rank[catalog.cand_product[row]])]


def test_a_category_boost_lifts_that_category(catalog, none_unavailable):
    q = catalog.query_ids[100]
    row = catalog.query_row[q]
    categories = {CATEGORIES[catalog.category_index[p]] for p in catalog.cand_product[row]}
    target = sorted(categories)[0]
    results = rank(catalog, q, {**ZERO, f"category_boost_{target}": 5.0}, none_unavailable)
    assert CATEGORIES[catalog.category_index[results.products[0]]] == target


def test_an_unavailable_item_is_demoted(catalog, normal, none_unavailable):
    q = catalog.query_ids[200]
    top = rank(catalog, q, normal, none_unavailable).products[0]
    gone = none_unavailable.copy()
    gone[top] = True
    heavy = {**normal, "oos_demotion": 100.0}
    assert top not in rank(catalog, q, heavy, gone).products
    assert rank(catalog, q, heavy, none_unavailable).products[0] == top  # the same item is fine when it is available


def test_a_stronger_demotion_pushes_an_unavailable_item_lower(catalog, normal, none_unavailable):
    q = catalog.query_ids[200]
    top = rank(catalog, q, normal, none_unavailable).products[0]
    gone = none_unavailable.copy()
    gone[top] = True
    mild = list(rank(catalog, q, {**normal, "oos_demotion": 0.2}, gone, top=40).products)
    firm = list(rank(catalog, q, {**normal, "oos_demotion": 1.0}, gone, top=40).products)
    assert firm.index(top) >= mild.index(top)


def test_quality_is_the_average_label_of_the_top_five_scaled_to_0_1():
    assert quality(np.array([3, 3, 3, 3, 3, 0, 0])) == 1.0
    assert quality(np.array([0, 0, 0, 0, 0, 3])) == 0.0
    assert quality(np.array([3, 3, 0, 0, 0])) == pytest.approx(0.4)
    assert quality(np.array([])) == 0.0


def test_quality_looks_only_at_the_top_five():
    assert quality(np.array([3, 3, 3, 3, 3, 0, 0, 0, 0, 0])) == quality(np.array([3, 3, 3, 3, 3]))


def test_the_catalog_loads_every_product_and_query(catalog):
    assert catalog.n_products == 1500 and len(catalog.query_ids) == 500 and catalog.cand_product.shape == (500, 50)
    assert catalog.popularity.min() >= 0.0 and catalog.popularity.max() == 1.0 and catalog.price_rank.min() >= 0.0
