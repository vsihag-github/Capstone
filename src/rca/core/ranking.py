"""The ranking engine (plan step 2). It lives in rca.core because the shop and the replay tool must run the very same code.

Ranking is a weighted sum of features worked out ahead of time (catalog.db holds `title_match` and `attr_match` for every
candidate of every query), so a ranking regression is just a change of weights: results get worse (measured against the relevance
labels) and the config difference is a real diff of numbers. A search costs a fraction of a millisecond of computer time.

    score = title_match_weight x title_match + attr_match_weight x attr_match + popularity_weight x popularity
            + freshness_weight x freshness + category_boost[category] - price_penalty x price_rank - oos_demotion x unavailable
"""

import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from rca.core.constants import CATEGORIES

TOP_N = 10
QUALITY_DEPTH = 5  # quality is the average relevance label of this many top results
MAX_LABEL = 3


@dataclass(frozen=True)
class Results:
    """The top results of one search: positions into the catalog's product arrays, their scores and relevance labels."""

    products: np.ndarray  # indexes into Catalog's product arrays (not product ids)
    scores: np.ndarray
    labels: np.ndarray

    def quality(self) -> float:
        return quality(self.labels)


def quality(labels: np.ndarray) -> float:
    """The average relevance label of the top 5, from 0 to 1."""
    top = np.asarray(labels)[:QUALITY_DEPTH]
    return float(top.mean() / MAX_LABEL) if len(top) else 0.0


class Catalog:
    """catalog.db as numpy arrays: one row per query holding its candidates, and one entry per product."""

    def __init__(self, path: Path):
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
            self.query_ids, self.query_category, self.query_text, self.query_type, volume = zip(
                *db.execute("SELECT id, category, text, type, volume FROM queries ORDER BY id"), strict=True
            )
            self.query_volume = np.array(volume, dtype=np.float64)  # relative: how often a query is searched among its type
            self.query_row = {q: i for i, q in enumerate(self.query_ids)}
            products = db.execute(
                "SELECT id, category, title, popularity, freshness, price, discount, in_stock FROM products ORDER BY id"
            ).fetchall()
            self.product_ids = np.array([p[0] for p in products], dtype=np.int64)
            self.product_row = {int(p): i for i, p in enumerate(self.product_ids)}
            self.product_category = [p[1] for p in products]
            self.product_title = [p[2] for p in products]
            self.base_price = np.array([p[5] for p in products])
            self.discount = np.array([p[6] for p in products])
            self.in_stock = np.array([bool(p[7]) for p in products])  # the baseline stock flag
            n_queries = len(self.query_ids)
            per_query = db.execute("SELECT COUNT(*) FROM candidates WHERE query_id = ?", (self.query_ids[0],)).fetchone()[0]
            rows = db.execute(
                "SELECT product_id, title_match, attr_match, label FROM candidates ORDER BY query_id, rank"
            ).fetchall()
        table = np.array(rows, dtype=np.float64).reshape(n_queries, per_query, 4)
        self.cand_product = np.vectorize(self.product_row.get, otypes=[np.int64])(table[:, :, 0].astype(np.int64))
        self.title_match = table[:, :, 1]
        self.attr_match = table[:, :, 2]
        self.label = table[:, :, 3].astype(np.int8)
        self.category_index = np.array([CATEGORIES.index(c) for c in self.product_category])
        # per-product features, each from 0 to 1
        self.popularity = _percentile(np.array([p[3] for p in products]))
        self.freshness = np.array([p[4] for p in products])
        self.price_rank = np.zeros(len(products))
        for index in range(len(CATEGORIES)):
            members = np.flatnonzero(self.category_index == index)
            self.price_rank[members] = _percentile(self.base_price[members])

    @property
    def n_products(self) -> int:
        return len(self.product_ids)


def _percentile(values: np.ndarray) -> np.ndarray:
    """Each value's rank scaled to 0 to 1 (ties broken by position, so the result is repeatable)."""
    order = np.argsort(values, kind="stable")
    ranks = np.empty(len(values))
    ranks[order] = np.arange(len(values))
    return ranks / max(len(values) - 1, 1)


def boosts(settings: Mapping[str, float]) -> np.ndarray:
    return np.array([settings[f"category_boost_{category}"] for category in CATEGORIES])


def rank(catalog: Catalog, query_id: int, settings: Mapping[str, float], unavailable: np.ndarray, top: int = TOP_N) -> Results:
    """Score the query's candidates with these settings and return the best `top`. Ties go to the lower product id, so the same
    inputs always give the same list. `unavailable` is a boolean per product."""
    row = catalog.query_row[query_id]
    product = catalog.cand_product[row]
    score = (
        settings["title_match_weight"] * catalog.title_match[row]
        + settings["attribute_match_weight"] * catalog.attr_match[row]
        + settings["popularity_weight"] * catalog.popularity[product]
        + settings["freshness_weight"] * catalog.freshness[product]
        + boosts(settings)[catalog.category_index[product]]
        - settings["price_penalty"] * catalog.price_rank[product]
        - settings["oos_demotion"] * unavailable[product]
    )
    order = np.lexsort((catalog.product_ids[product], -score))[:top]
    return Results(products=product[order], scores=score[order], labels=catalog.label[row][order])
