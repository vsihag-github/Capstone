"""The numbers the plan states for the shop, pinned: segment factors, KPI, rhythm, latency, ranker history, fingerprints."""

import pytest
from pydantic import ValidationError

from rca.core.spec import Spec, get_spec, load_spec
from rca.core.spec.incidents import Slice


@pytest.fixture(scope="module")
def spec() -> Spec:
    return load_spec()


def test_segment_factors_are_the_plans_table(spec):
    factors = spec.shop.factors()
    assert {k: round(v, 3) for k, v in factors["query"].items()} == {"head": 1.223, "torso": 0.904, "tail": 0.585}
    assert {k: round(v, 3) for k, v in factors["device"].items()} == {"web": 1.184, "ios": 1.023, "android": 0.700}
    assert {k: round(v, 3) for k, v in factors["category"].items()} == {
        "home": 1.041,
        "apparel": 0.932,
        "electronics": 0.986,
        "beauty": 1.096,
        "toys": 0.932,
    }


def test_each_dimensions_factors_average_to_one_over_its_traffic(spec):
    for dimension, shares in spec.shop.mix.dimensions().items():
        assert sum(shares[k] * spec.shop.factors()[dimension][k] for k in shares) == pytest.approx(1.0)


def test_the_overall_kpi_and_shares_stay_at_their_baselines(spec):
    shop = spec.shop
    assert shop.overall_kpi() == pytest.approx(0.091, abs=0.0005)
    weights, rates = shop.cell_shares(), shop.cell_rates()
    assert sum(weights[k] * click for k, (click, _) in rates.items()) == pytest.approx(0.65)
    clicks = sum(weights[k] * click for k, (click, _) in rates.items())
    assert sum(weights[k] * click * cart for k, (click, cart) in rates.items()) / clicks == pytest.approx(0.14)
    assert sum(weights.values()) == pytest.approx(1.0)


def test_segments_differ_by_up_to_about_forty_percent_or_more(spec):
    """Without differences between segments a traffic-mix incident cannot be shown."""
    kpis = {cell: click * cart for cell, (click, cart) in spec.shop.cell_rates().items()}
    assert max(kpis.values()) / min(kpis.values()) > 1.4
    assert kpis[("head", "beauty", "web")] > kpis[("tail", "toys", "android")]


def test_sessions_per_hour_is_about_33_thousand(spec):
    assert spec.shop.scale.sessions_per_hour == pytest.approx(33_333, abs=1)


def test_the_campaign_lowers_the_kpi_by_about_26_percent_not_27(spec):
    """The plan says about 27%; with these factors and a proportional rescale of the rest of the mix it is 25.9%."""
    mix = {name: dict(shares) for name, shares in spec.shop.mix.dimensions().items()}
    for dimension, segment, new in (("query", "tail", 0.55), ("device", "android", 0.50)):
        rest = 1 - mix[dimension][segment]
        mix[dimension] = {k: (new if k == segment else v * (1 - new) / rest) for k, v in mix[dimension].items()}
    drop = 1 - spec.shop.overall_kpi(mix) / spec.shop.overall_kpi()
    assert drop == pytest.approx(0.259, abs=0.005)


def test_daily_rhythm_peaks_and_troughs(spec):
    rhythm = spec.shop.rhythm
    assert rhythm.traffic_multiplier(20) == pytest.approx(1.30) and rhythm.traffic_multiplier(8) == pytest.approx(0.70)
    assert rhythm.kpi_multiplier(21) == pytest.approx(1.05) and rhythm.kpi_multiplier(9) == pytest.approx(0.95)
    assert sum(rhythm.traffic_multiplier(h) for h in range(24)) / 24 == pytest.approx(1.0)


def test_latency_quantiles_are_close_to_the_approved_ones(spec):
    got = spec.shop.latency.quantiles()
    assert got["p50"] == pytest.approx(150, rel=0.10) and got["p95"] == pytest.approx(400, rel=0.10)
    assert got["p99"] == pytest.approx(800, rel=0.10)
    assert got["timeout_share"] < 0.0005


def test_a_five_times_slowdown_gives_the_plans_median_and_timeouts(spec):
    got = spec.shop.latency.quantiles(slowdown=5.0)
    assert got["p50"] == pytest.approx(720, rel=0.03)
    assert got["timeout_share"] == pytest.approx(0.047, abs=0.004)


def test_the_latency_sampler_is_deterministic(spec):
    lat = spec.shop.latency
    assert list(lat.sample(100, seed=3)) == list(lat.sample(100, seed=3))
    assert list(lat.sample(100, seed=3)) != list(lat.sample(100, seed=4))


def test_the_ranker_history_ends_at_the_normal_values(spec):
    ranker = spec.ranker
    history = ranker.replay()
    assert len(history) == 41 and ranker.current() == ranker.normal()
    assert history[0]["popularity_weight"] == 0.25 and history[-1]["popularity_weight"] == 0.3
    assert "v42" not in {v.id for v in ranker.versions}  # regression versions come from the fault definitions


def test_the_demo_incident_faults_are_inside_the_ranker_ranges(spec):
    cl01 = next(i for i in spec.checklist.incident if i.id == "CL-01")
    for name, value in cl01.faults[0].knobs.items():
        assert spec.ranker.settings[name].min <= value <= spec.ranker.settings[name].max


def test_fingerprints_differ_between_incidents_and_read_the_slice(spec):
    prints = {i.id: i.fingerprint() for i in spec.checklist.incident}
    assert len(set(prints.values())) == 13
    assert prints["CL-09"] == (("inventory",), "category=apparel+home+toys", "RC-9009")
    assert prints["CL-06"][0] == ("inventory", "ranking") and prints["CL-06"][1] == "all|category=home"


def test_slice_label_is_stable_and_sorted():
    assert Slice().label() == "all"
    assert Slice(categories=["toys", "apparel"], devices=["ios"]).label() == "category=apparel+toys,device=ios"


def test_the_spec_is_read_only_and_shared(spec):
    with pytest.raises(ValidationError):
        spec.shop.scale.click_share = 0.9
    assert get_spec() is get_spec()
