"""Shopper behaviour (plan step 3): the rules that turn a fault into a fall in the funnel.

Plain functions that take a number or a numpy array, used by the live simulator (one shopper at a time) and by the backfill
(a whole batch at once), so the two give the same numbers. Every parameter comes from `spec/shop.toml` (and
`spec/calibration.toml` for the few that were tuned). Nothing here holds a probability of its own.

A session has one cell (query type, category, device), set by its first search: later searches are of the same type and category.
The chance to click on a search is
    p_click = base(cell) x relevance_factor x patience(response time) / mean patience
and the chance to add a clicked item to the cart is
    p_cart = base(cell) x (item available) x price_factor x KPI rhythm / the cell's baseline mean of (available x price_factor)
The two divisions are what keep promotions and ordinary slowness from biasing the baseline: at baseline the average chance is
the cell's own. The per-cell bases are solved from the session-level targets of `ShopSpec.cell_rates`, so the simulated baseline
reproduces the specification's cell rates (and a campaign's drop agrees with the specification's own arithmetic).
"""

from dataclasses import dataclass

import numpy as np

from rca.core.constants import CATEGORIES
from rca.core.ranking import Catalog, rank
from rca.core.spec import Spec
from rca.core.spec.shop import Behaviour

Cell = tuple[str, str, str]  # (query type, category, device)
TOP = 10
SOLVER_STEPS = 60


def _out(value):
    """A plain float for a single number, an array otherwise."""
    return value.item() if np.ndim(value) == 0 else value


# ---------------------------------------------------------------------------------------------------------------- one rule each
def patience(ms, b: Behaviour, timeout_ms: float):
    """1 up to `patience_free_ms`, then falling off; a timeout means no results, so no click."""
    ms = np.asarray(ms, dtype=float)
    kept = np.where(ms <= b.patience_free_ms, 1.0, np.exp(-(ms - b.patience_free_ms) / b.patience_scale_ms))
    return _out(np.where(ms >= timeout_ms, 0.0, kept))


def relevance_factor(quality, baseline_quality, b: Behaviour):
    """(quality / baseline quality) ^ exponent, never above the cap."""
    ratio = np.asarray(quality, dtype=float) / np.maximum(np.asarray(baseline_quality, dtype=float), 1e-9)
    return _out(np.minimum(ratio**b.relevance_exponent, b.relevance_cap))


def price_factor(price_ratio, b: Behaviour):
    """(price / base price) ^ -elasticity: a promotion (ratio below 1) raises the chance, a price rise lowers it."""
    return _out(np.asarray(price_ratio, dtype=float) ** (-b.price_elasticity))


def position_weights(b: Behaviour, n: int = TOP) -> np.ndarray:
    """The chance of looking at rank r is proportional to 1 / r^exponent; they sum to 1."""
    weights = np.arange(1, n + 1, dtype=float) ** (-b.position_bias_exponent)
    return weights / weights.sum()


def search_count_pmf(b: Behaviour) -> np.ndarray:
    """P(a session makes k searches), k = 1 to max: it goes on with the extra-search chance, up to the limit."""
    q = b.extra_search_probability
    pmf = np.array([q ** (k - 1) * (1 - q) for k in range(1, b.max_searches)] + [q ** (b.max_searches - 1)])
    return pmf


def mean_searches(b: Behaviour) -> float:
    return float(np.dot(np.arange(1, b.max_searches + 1), search_count_pmf(b)))


def draw_search_counts(rng: np.random.Generator, size: int, b: Behaviour) -> np.ndarray:
    return rng.choice(np.arange(1, b.max_searches + 1), size=size, p=search_count_pmf(b))


def think_seconds(rng: np.random.Generator, median_s: float, b: Behaviour, size: int | None = None):
    """A lognormal wait around the median."""
    return _out(median_s * np.exp(b.think_sigma * rng.standard_normal(size)))


def session_share(per_search_chance, pmf: np.ndarray):
    """P(at least one of a session's searches succeeds) when each succeeds with this chance."""
    p = np.asarray(per_search_chance, dtype=float)
    return 1.0 - sum(pmf[k - 1] * (1.0 - p) ** k for k in range(1, len(pmf) + 1))


def solve_per_search(target_share, pmf: np.ndarray):
    """The per-search chance whose session share is the target (bisection: the share only rises with the chance)."""
    low, high = np.zeros_like(np.asarray(target_share, dtype=float)), np.ones_like(np.asarray(target_share, dtype=float))
    for _ in range(SOLVER_STEPS):
        middle = (low + high) / 2
        below = session_share(middle, pmf) < target_share
        low, high = np.where(below, middle, low), np.where(below, high, middle)
    return (low + high) / 2


def hour_of_day(moment) -> float:
    """Hours since midnight UTC, with the minutes and seconds as a fraction (what the daily rhythm is a function of)."""
    return moment.hour + moment.minute / 60 + moment.second / 3600


def click_chance(base, relevance, patience_value, patience_mean):
    """A cell's per-search click chance (`base`: a number or an array over sessions) after relevance and patience, at most 1."""
    return np.minimum(base * relevance * patience_value / patience_mean, 1.0)


def cart_chance(base, item_factor, kpi_multiplier, cart_mult_mean):
    """The chance a clicked item goes in the cart: the cell's `base` x (available x price factor) x the KPI rhythm, divided by the
    cell's baseline mean of that product so promotions do not bias the baseline; at most 1."""
    return np.minimum(base * item_factor * kpi_multiplier / cart_mult_mean, 1.0)


def abandonment_probability(spec: Spec) -> float:
    """The share of checkouts abandoned before paying, so that with the baseline payment route the completion share is the target:
    completion = (1 - abandonment) x (1 - payment failure)."""
    scale = spec.shop.scale
    return 1.0 - scale.checkout_completion_share / (1.0 - scale.payment_failure_share)


def checkout_start_chance(base_share, fee, cart_value, sensitivity, normaliser):
    """Checkout start x exp(-k x fee / cart value) / its baseline mean: a dearer delivery, relative to the cart, deters."""
    return np.minimum(base_share * np.exp(-sensitivity * np.asarray(fee) / np.asarray(cart_value)) / normaliser, 1.0)


# ------------------------------------------------------------------------------------------------------- a state of the shop
@dataclass(frozen=True)
class StateTables:
    """What every query shows right now (a ranker, stock, prices): enough to decide clicks and carts without searching."""

    quality: np.ndarray  # (queries,) quality of the top results
    rows: np.ndarray  # (queries, 10) product rows shown, in order
    available: np.ndarray  # (queries, 10) bool
    price: np.ndarray  # (queries, 10) current price of each shown item
    cart_weight: np.ndarray  # (queries, 10) position weight x available x price factor
    cart_mult: np.ndarray  # (queries,) their sum: the expected cart multiplier of a click

    def item_given_cart(self) -> np.ndarray:
        """(queries, 10) cumulative chance of each rank being the carted item, given that a cart happened."""
        total = np.maximum(self.cart_mult[:, None], 1e-12)
        return np.cumsum(self.cart_weight / total, axis=1)


def compute_state(
    catalog: Catalog,
    spec: Spec,
    settings_by_category: dict[str, dict[str, float]],
    unavailable: np.ndarray,
    multiplier: dict[str, float],
    promo_discount: np.ndarray,
) -> StateTables:
    """Rank every query once for this state of the shop. About 0.15 s for 5,000 queries; the backfill does it once per state."""
    b = spec.shop.behaviour
    weights, count = position_weights(b), len(catalog.query_ids)
    rows, quality = np.zeros((count, TOP), dtype=np.int64), np.zeros(count)
    for index, query_id in enumerate(catalog.query_ids):
        found = rank(catalog, int(query_id), settings_by_category[catalog.query_category[index]], unavailable)
        rows[index, : len(found.products)] = found.products
        quality[index] = found.quality()
    by_category = np.array([multiplier[c] for c in CATEGORIES])
    ratio = by_category[catalog.category_index[rows]] * (1.0 - promo_discount[rows])
    available = ~unavailable[rows]
    cart_weight = weights * available * price_factor(ratio, b)
    return StateTables(quality, rows, available, catalog.base_price[rows] * ratio, cart_weight, cart_weight.sum(axis=1))


# --------------------------------------------------------------------------------------------------------------- the baseline
@dataclass(frozen=True)
class Baseline:
    """Everything derived from the specification and the catalog at the baseline state of the shop."""

    state: StateTables
    click_base: dict[Cell, float]  # per-search click chance of each cell, before relevance and patience
    cart_base: dict[Cell, float]  # per-click add-to-cart chance of each cell, before availability and price
    patience_mean: float
    cart_mult_mean: dict[tuple[str, str], float]  # baseline mean cart multiplier by (query type, category)
    checkout_normaliser: float  # baseline mean of exp(-k x fee / cart value) over carts
    checkout_start_base: float  # the chance a cart starts checkout when delivery costs nothing extra relative to the baseline
    sensitivity: float
    pmf: np.ndarray

    def click_chance(self, cell: Cell, relevance, patience_value):
        return click_chance(self.click_base[cell], relevance, patience_value, self.patience_mean)

    def cart_chance(self, cell: Cell, cart_mult_value, kpi_multiplier=1.0):
        return cart_chance(self.cart_base[cell], cart_mult_value, kpi_multiplier, self.cart_mult_mean[cell[0], cell[1]])


def baseline_world(spec: Spec, catalog: Catalog):
    """The shop's own baseline state, as arrays: the normal ranker everywhere, the catalog's stock flags and promotions."""
    normal = spec.ranker.normal()
    return {c: normal for c in CATEGORIES}, ~catalog.in_stock, dict.fromkeys(CATEGORIES, 1.0), catalog.discount


def build_baseline(spec: Spec, catalog: Catalog) -> Baseline:
    """Solve the per-cell chances so the model reproduces `ShopSpec.cell_rates`, plus the normalisers that keep it unbiased."""
    b, shop, calibration = spec.shop.behaviour, spec.shop, spec.calibration
    pmf = search_count_pmf(b)
    state = compute_state(catalog, spec, *baseline_world(spec, catalog))
    rng = np.random.default_rng(shop.latency.check_seed)
    patience_mean = float(np.mean(patience(shop.latency.sample(200_000, rng=rng), b, shop.latency.timeout_ms)))
    cart_mult_mean = {}
    for kind in shop.mix.query:
        for category in shop.mix.category:
            members = [
                i
                for i, (t, c) in enumerate(zip(catalog.query_type, catalog.query_category, strict=True))
                if t == kind and c == category
            ]
            volume = catalog.query_volume[members]
            cart_mult_mean[kind, category] = float(np.average(state.cart_mult[members], weights=volume))
    cells, rates = shop.cells(), shop.cell_rates()
    click_target = np.array([rates[c][0] for c in cells])
    cart_target = np.array([rates[c][0] * rates[c][1] for c in cells])  # sessions with a cart per session
    click_p = solve_per_search(click_target, pmf)
    search_cart_p = solve_per_search(cart_target, pmf)  # a search that ends in a cart: click then cart
    cart_p = np.minimum(search_cart_p / click_p, 1.0)
    sensitivity = calibration.delivery_sensitivity if calibration.delivery_sensitivity is not None else b.delivery_fee_sensitivity
    return Baseline(
        state=state,
        click_base={c: float(min(p * calibration.click_scale, 1.0)) for c, p in zip(cells, click_p, strict=True)},
        cart_base={c: float(min(p * calibration.cart_scale, 1.0)) for c, p in zip(cells, cart_p, strict=True)},
        patience_mean=patience_mean,
        cart_mult_mean=cart_mult_mean,
        checkout_normaliser=_checkout_normaliser(spec, catalog, state, sensitivity),
        checkout_start_base=shop.scale.checkout_start_share * calibration.checkout_start_scale,
        sensitivity=sensitivity,
        pmf=pmf,
    )


def _checkout_normaliser(spec: Spec, catalog: Catalog, state: StateTables, sensitivity: float) -> float:
    """The baseline mean of exp(-k x fee / value) over carts (spread over queries by volume, over ranks by cart weight)."""
    scale = spec.shop.scale
    fee = np.where(state.price >= scale.free_delivery_threshold, 0.0, scale.delivery_fee)
    weight = catalog.query_volume[:, None] * state.cart_weight
    return float(np.sum(weight * np.exp(-sensitivity * fee / state.price)) / np.sum(weight))


def tracked_items(spec: Spec, catalog: Catalog, baseline: Baseline) -> list[int]:
    """The product ids most clicked at baseline (as many as `telemetry.tracked_items`): `item_hour` keeps rows only for these,
    plus one row for every other item. A query's share of searches is its type's share x its category's share x its volume among
    queries of that type and category; a click lands on rank r with the position weight."""
    shop, weights, state = spec.shop, position_weights(spec.shop.behaviour), baseline.state
    share = np.zeros(len(catalog.query_ids))
    for kind in shop.mix.query:
        for category in shop.mix.category:
            members = np.array(
                [t == kind and c == category for t, c in zip(catalog.query_type, catalog.query_category, strict=True)]
            )
            share[members] = (
                shop.mix.query[kind]
                * shop.mix.category[category]
                * catalog.query_volume[members]
                / catalog.query_volume[members].sum()
            )
    clicks = np.zeros(catalog.n_products)
    np.add.at(clicks, state.rows.ravel(), (share[:, None] * weights).ravel())
    best = np.argsort(-clicks, kind="stable")[: shop.telemetry.tracked_items]
    return [int(catalog.product_ids[row]) for row in best]
