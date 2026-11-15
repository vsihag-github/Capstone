"""spec/shop.toml: scale, funnel, traffic mix, segment factors, daily rhythm, latency, catalog and behaviour (plan step 1)."""

from itertools import product

import numpy as np

from rca.core.spec.base import Frozen

Cell = tuple[str, str, str]  # (query type, category, device)


class Scale(Frozen):
    searches_per_hour: int
    searches_per_session: float
    click_share: float
    cart_per_click: float
    checkout_start_share: float
    checkout_completion_share: float
    payment_failure_share: float
    abandonment_share: float
    free_delivery_threshold: float
    delivery_fee: float
    promo_code_order_share: float
    promo_code_leave_share: float
    kpi_baseline: float

    @property
    def sessions_per_hour(self) -> float:
        return self.searches_per_hour / self.searches_per_session


class TimeSpec(Frozen):
    session_window_minutes: int
    history_days: int
    bucket_minutes: int


class Mix(Frozen):
    query: dict[str, float]
    device: dict[str, float]
    category: dict[str, float]

    def dimensions(self) -> dict[str, dict[str, float]]:
        return {"query": self.query, "device": self.device, "category": self.category}


class SegmentSplit(Frozen):
    click_exponent: float
    cart_exponent: float


class Segments(Frozen):
    query: dict[str, float]
    device: dict[str, float]
    category: dict[str, float]
    split: SegmentSplit

    def targets(self) -> dict[str, dict[str, float]]:
        return {"query": self.query, "device": self.device, "category": self.category}


class Rhythm(Frozen):
    traffic_amplitude: float
    traffic_peak_hour: float
    kpi_amplitude: float
    kpi_peak_hour: float

    def traffic_multiplier(self, hour):
        """A number of hours since midnight (or an array of them) gives the traffic multiplier for it."""
        return 1 + self.traffic_amplitude * np.cos(2 * np.pi * (np.asarray(hour) - self.traffic_peak_hour) / 24)

    def kpi_multiplier(self, hour):
        return 1 + self.kpi_amplitude * np.cos(2 * np.pi * (np.asarray(hour) - self.kpi_peak_hour) / 24)


class LatencySpec(Frozen):
    fast_share: float
    fast_median_ms: float
    slow_median_ms: float
    sigma: float
    timeout_ms: float
    target_p50_ms: float
    target_p95_ms: float
    target_p99_ms: float
    quantile_tolerance: float
    check_samples: int
    check_seed: int

    def sample(
        self, n: int, seed: int | None = None, slowdown: float = 1.0, rng: np.random.Generator | None = None
    ) -> np.ndarray:
        """Request times in ms: a mixture of two lognormals; a fault multiplies every time by `slowdown`.

        Pass `rng` to draw from a running stream (as the shop does); otherwise a fresh one is made from `seed`."""
        rng = rng or np.random.default_rng(self.check_seed if seed is None else seed)
        slow = rng.random(n) >= self.fast_share
        median = np.where(slow, self.slow_median_ms, self.fast_median_ms)
        return slowdown * median * np.exp(rng.normal(0.0, self.sigma, n))

    def quantiles(self, n: int | None = None, seed: int | None = None, slowdown: float = 1.0) -> dict[str, float]:
        times = self.sample(self.check_samples if n is None else n, seed, slowdown)
        p50, p95, p99 = np.percentile(times, [50, 95, 99])
        return {
            "p50": float(p50),
            "p95": float(p95),
            "p99": float(p99),
            "timeout_share": float(np.mean(times >= self.timeout_ms)),
        }


class CatalogSpec(Frozen):
    seed: int
    products: int
    products_per_category: int
    distinct_queries: int
    queries_head: int
    queries_torso: int
    queries_tail: int
    out_of_stock_share: float
    promotion_share: float
    discount_min: float
    discount_max: float
    price_sigma: float
    candidates_per_query: int
    seed_share: float
    seed_file: str
    price_median: dict[str, float]


class Behaviour(Frozen):
    relevance_exponent: float
    price_elasticity: float
    patience_free_ms: float
    patience_scale_ms: float
    position_bias_exponent: float
    relevance_cap: float
    extra_search_probability: float
    max_searches: int
    think_sigma: float
    think_search_to_click_s: float
    think_click_to_cart_s: float
    think_between_searches_s: float
    think_cart_to_checkout_s: float
    think_checkout_to_payment_s: float
    delivery_fee_sensitivity: float


class TelemetrySpec(Frozen):
    flush_seconds: float
    tracked_items: int
    log_sample_every: int
    log_errors_per_minute: int
    session_idle_minutes: float
    history_seed: int


class CategoryVocab(Frozen):
    types: list[str]
    brands: list[str]
    attributes: dict[str, list[str]]


class ShopSpec(Frozen):
    scale: Scale
    time: TimeSpec
    mix: Mix
    segments: Segments
    rhythm: Rhythm
    latency: LatencySpec
    catalog: CatalogSpec
    behaviour: Behaviour
    telemetry: TelemetrySpec
    vocab: dict[str, CategoryVocab]

    # ---- segment conversion: edit the targets, the factors are derived ------------------------------------------------------
    def factors(self) -> dict[str, dict[str, float]]:
        """Relative factor of each segment: its target KPI divided by the traffic-weighted mean of its dimension."""
        out = {}
        for dimension, targets in self.segments.targets().items():
            shares = self.mix.dimensions()[dimension]
            mean = sum(shares[name] * targets[name] for name in shares)
            out[dimension] = {name: targets[name] / mean for name in shares}
        return out

    def cells(self) -> list[Cell]:
        return list(product(self.mix.query, self.mix.category, self.mix.device))

    def cell_shares(self, mix: dict[str, dict[str, float]] | None = None) -> dict[Cell, float]:
        """Share of searches in each cell, for the baseline mix or a changed one (the dimensions are independent)."""
        shares = mix or self.mix.dimensions()
        return {(q, c, d): shares["query"][q] * shares["category"][c] * shares["device"][d] for q, c, d in self.cells()}

    def cell_rates(self) -> dict[Cell, tuple[float, float]]:
        """(click share, add-to-cart per click) of each cell: the factor is split between the two steps, then renormalised so
        the overall click share and the overall cart share stay at their baselines."""
        factors, split, scale = self.factors(), self.segments.split, self.scale
        raw = {}
        for q, c, d in self.cells():
            factor = factors["query"][q] * factors["category"][c] * factors["device"][d]
            raw[(q, c, d)] = (
                scale.click_share * factor**split.click_exponent,
                scale.cart_per_click * factor**split.cart_exponent,
            )
        weights = self.cell_shares()
        mean_click = sum(weights[k] * click for k, (click, _) in raw.items())
        mean_cart = (
            sum(weights[k] * click * cart for k, (click, cart) in raw.items()) / mean_click
        )  # carts are per clicking session
        return {
            k: (click * scale.click_share / mean_click, cart * scale.cart_per_click / mean_cart)
            for k, (click, cart) in raw.items()
        }

    def campaign_mix(self, tail_share: float, android_share: float) -> dict[str, dict[str, float]]:
        """The traffic mix during a campaign: tail queries and Android sessions at these shares, the rest of each mix shrinking in
        proportion."""
        mix = {name: dict(shares) for name, shares in self.mix.dimensions().items()}
        for dimension, segment, new in (("query", "tail", tail_share), ("device", "android", android_share)):
            rest = 1 - mix[dimension][segment]
            mix[dimension] = {k: (new if k == segment else share * (1 - new) / rest) for k, share in mix[dimension].items()}
        return mix

    def overall_kpi(self, mix: dict[str, dict[str, float]] | None = None) -> float:
        """Search-to-cart KPI for a traffic mix (the baseline mix if none is given); rates inside cells do not change."""
        weights, rates = self.cell_shares(mix), self.cell_rates()
        return sum(weights[k] * click * cart for k, (click, cart) in rates.items())
