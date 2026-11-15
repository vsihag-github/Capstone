"""The ranking engine on the real catalog: the CL-01 weights make results worse, and a search is cheap (step 2)."""

import time

import numpy as np
import pytest

from rca.core.ranking import Catalog, rank
from rca.core.spec import load_spec


@pytest.fixture(scope="module")
def catalog(real_catalog_path):
    return Catalog(real_catalog_path)


@pytest.fixture(scope="module")
def sample(catalog):
    return [int(q) for q in np.random.default_rng(1).choice(catalog.query_ids, 500, replace=False)]


def average_quality(catalog, settings, ids):
    nothing_gone = np.zeros(catalog.n_products, dtype=bool)
    return float(np.mean([rank(catalog, q, settings, nothing_gone).quality() for q in ids]))


def settings_for(incident_id):
    spec = load_spec()
    incident = next(i for i in spec.checklist.incident if i.id == incident_id)
    return {**spec.ranker.normal(), **incident.faults[0].knobs}


def test_the_normal_settings_give_good_results(catalog, sample):
    assert average_quality(catalog, load_spec().ranker.normal(), sample) > 0.6


def test_the_cl01_weights_lower_quality_by_a_lot(catalog, sample):
    normal = average_quality(catalog, load_spec().ranker.normal(), sample)
    broken = average_quality(catalog, settings_for("CL-01"), sample)
    assert broken < normal * 0.85, f"quality fell only from {normal:.3f} to {broken:.3f}"


def test_a_milder_change_lowers_quality_less(catalog, sample):
    normal = average_quality(catalog, load_spec().ranker.normal(), sample)
    cl01, cl06, cl11 = (average_quality(catalog, settings_for(i), sample) for i in ("CL-01", "CL-06", "CL-11"))
    assert cl01 < cl06 < normal and cl11 < normal


def test_a_search_costs_well_under_ten_milliseconds(catalog, sample):
    normal, nothing_gone = load_spec().ranker.normal(), np.zeros(catalog.n_products, dtype=bool)
    start = time.perf_counter()
    for q in sample:
        rank(catalog, q, normal, nothing_gone)
    assert (time.perf_counter() - start) / len(sample) < 0.002  # about 0.03 ms measured; the plan's limit is 10


def test_the_catalog_loads_in_a_few_seconds(real_catalog_path):
    start = time.perf_counter()
    Catalog(real_catalog_path)
    assert time.perf_counter() - start < 10
