"""`rca build-catalog`: the product and query catalog with relevance labels, written to catalog.db (plan step 1).

Everything comes from the specification and a fixed seed, so the same seed gives the same catalog. About a fifth of the
products and queries are real (spec/seed/seed.json, extracted once from ESCI and WANDS by tools/make_seed.py); the rest are
generated from the vocabularies in spec/shop.toml. The build never uses the network.
"""

import hashlib
import json
import os
import re
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from itertools import combinations, product
from pathlib import Path

import numpy as np

from rca.core.constants import CATEGORIES
from rca.core.spec import REPO_ROOT, Spec
from rca.core.spec.shop import CategoryVocab

TOKENS = re.compile(r"[a-z0-9]+")
ZIPF_EXPONENT = 0.8  # within a query type, the volume of the query at rank r is proportional to 1 / r^0.8
POPULARITY_SIGMA = 1.0  # spread of the lognormal that gives each product its base popularity
TABLES = ("meta", "products", "queries", "candidates")

SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE products (
  id INTEGER PRIMARY KEY, category TEXT NOT NULL, type TEXT, attributes TEXT NOT NULL, title TEXT NOT NULL,
  popularity REAL NOT NULL, freshness REAL NOT NULL, price REAL NOT NULL, discount REAL NOT NULL, in_stock INTEGER NOT NULL,
  seeded INTEGER NOT NULL
);
CREATE TABLE queries (
  id INTEGER PRIMARY KEY, text TEXT NOT NULL UNIQUE, type TEXT NOT NULL, category TEXT NOT NULL, product_type TEXT,
  attributes TEXT NOT NULL, volume REAL NOT NULL, seeded INTEGER NOT NULL
);
CREATE TABLE candidates (
  query_id INTEGER NOT NULL, rank INTEGER NOT NULL, product_id INTEGER NOT NULL, lexical_score INTEGER NOT NULL,
  title_match REAL NOT NULL, attr_match REAL NOT NULL, label INTEGER NOT NULL, PRIMARY KEY (query_id, rank)
);
"""


@dataclass
class Item:
    """A product (text is its title) or a query (text is what the shopper types)."""

    category: str
    text: str
    kind: str | None  # a product's type, or the product type a query asks for; None if it cannot be told
    attributes: dict[str, str]  # brand and attribute values by kind
    seeded: bool = False
    id: int = 0
    extras: dict = field(default_factory=dict)  # product: popularity, freshness, price, discount, in_stock; query: type, volume


def tokens(text: str) -> list[str]:
    return TOKENS.findall(text.lower())


def _mentions(words: list[str], phrase: str) -> bool:
    return f" {' '.join(tokens(phrase))} " in f" {' '.join(words)} "


def infer_structure(text: str, vocab: CategoryVocab) -> tuple[str | None, dict[str, str]]:
    """The product type and attribute values a real title or query mentions, found from the vocabulary (the longest type wins)."""
    words = tokens(text)
    found = [t for t in vocab.types if _mentions(words, t)]
    attributes = {k: v for k, values in vocab.attributes.items() for v in values if _mentions(words, v)}
    brand = next((b for b in vocab.brands if _mentions(words, b)), None)
    if brand:
        attributes["brand"] = brand.lower()  # brands are compared in lowercase, as the product and query attributes are
    return (max(found, key=len) if found else None), attributes


def allocate(total: int, shares: dict[str, float]) -> dict[str, int]:
    """Split a total over the shares with the largest-remainder rule, so the parts add up exactly."""
    raw = {k: total * v for k, v in shares.items()}
    out = {k: int(v) for k, v in raw.items()}
    for k in sorted(raw, key=lambda k: (raw[k] - out[k], k), reverse=True)[: total - sum(out.values())]:
        out[k] += 1
    return out


def relevance_label(query: Item, product_item: Item) -> int:
    """3 if the type matches and every attribute the query names does; 2 if the type and some attributes match; 1 if only the
    category (or the type, with no attribute) matches; 0 otherwise."""
    if product_item.category != query.category:
        return 0
    if query.kind is None or product_item.kind is None or product_item.kind != query.kind:
        return 1
    matches = sum(1 for kind, value in query.attributes.items() if product_item.attributes.get(kind) == value)
    if matches == len(query.attributes):
        return 3
    return 2 if matches else 1


# ---------------------------------------------------------------------------------------------------------------- products
def _real_products(spec: Spec, seed: dict | None, category: str, limit: int) -> list[tuple[int | None, Item]]:
    """(index in the seed file, product) for the real products of a category."""
    vocab, out = spec.shop.vocab[category], []
    for index, record in enumerate(seed["products"] if seed else []):
        if record["category"] == category and len(out) < limit:
            kind, attributes = infer_structure(record["title"], vocab)
            attributes["brand"] = record["brand"].lower() if record["brand"] else attributes.get("brand", "")
            out.append((index, Item(category, record["title"], kind, attributes, seeded=True)))
    return out


def _generated_products(spec: Spec, category: str, count: int, rng) -> list[tuple[int | None, Item]]:
    vocab = spec.shop.vocab[category]
    names = list(vocab.attributes)
    space = list(product(vocab.types, vocab.brands, *(vocab.attributes[n] for n in names)))
    out = []
    for i in sorted(rng.choice(len(space), size=count, replace=False)):
        kind, brand, *values = space[i]
        attributes = {"brand": brand.lower(), **dict(zip(names, values, strict=True))}
        out.append((None, Item(category, " ".join([brand, *values, kind]), kind, attributes)))
    return out


def build_products(spec: Spec, seed: dict | None, rng) -> tuple[list[Item], dict[int, int]]:
    """All products with ids 1 to N, and the map from a seed-file product index to its product id."""
    cat, products, seed_ids = spec.shop.catalog, [], {}
    for category in CATEGORIES:
        entries = _real_products(spec, seed, category, cat.products_per_category)
        entries += _generated_products(spec, category, cat.products_per_category - len(entries), rng)
        entries = [entries[i] for i in rng.permutation(len(entries))]  # mix the real and the generated ones
        n = len(entries)
        popularity = rng.lognormal(0.0, POPULARITY_SIGMA, n)
        freshness = rng.random(n)  # 1 is brand new, 0 is old
        price = np.maximum(1.0, np.round(cat.price_median[category] * rng.lognormal(0.0, cat.price_sigma, n), 2))
        promoted = rng.random(n) < cat.promotion_share
        discount = np.where(promoted, np.round(rng.uniform(cat.discount_min, cat.discount_max, n), 2), 0.0)
        in_stock = rng.random(n) >= cat.out_of_stock_share
        for j, (seed_index, item) in enumerate(entries):
            item.id = len(products) + 1
            item.extras = {
                "popularity": float(popularity[j]),
                "freshness": float(freshness[j]),
                "price": float(price[j]),
                "discount": float(discount[j]),
                "in_stock": int(in_stock[j]),
            }
            products.append(item)
            if seed_index is not None:
                seed_ids[seed_index] = item.id
    return products, seed_ids


# ----------------------------------------------------------------------------------------------------------------- queries
def _generated_queries(spec: Spec, category: str, query_type: str, count: int, used: set, rng) -> list[Item]:
    vocab = spec.shop.vocab[category]
    modifiers = [("brand", b) for b in vocab.brands] + [(k, v) for k, values in vocab.attributes.items() for v in values]
    if query_type == "head":  # every plain product type first, then a brand with a product type
        plain = [((), t) for t in vocab.types]
        rest = [((("brand", b),), t) for t in vocab.types for b in vocab.brands]
    elif query_type == "torso":
        plain, rest = [], [((m,), t) for t in vocab.types for m in modifiers]
    else:
        plain, rest = [], [(pair, t) for t in vocab.types for pair in combinations(modifiers, 2) if pair[0][0] != pair[1][0]]
    fresh = [(" ".join([*(v for _, v in mods), t]).lower(), mods, t) for mods, t in rest]
    fresh = [x for x in fresh if x[0] not in used]
    picks = [(t, mods, t) for mods, t in plain if t not in used][:count]
    picks += [fresh[i] for i in rng.permutation(len(fresh))[: max(0, count - len(picks))]]
    return [Item(category, text, t, {kind: value.lower() for kind, value in mods}) for text, mods, t in picks[:count]]


def build_queries(
    spec: Spec, seed: dict | None, product_ids: dict[int, int], rng
) -> tuple[list[Item], dict[tuple[int, int], int]]:
    """All queries with ids and volume weights, and the real relevance labels as {(query id, product id): label}."""
    cat = spec.shop.catalog
    wanted = {"head": cat.queries_head, "torso": cat.queries_torso, "tail": cat.queries_tail}
    quota = {kind: allocate(n, spec.shop.mix.category) for kind, n in wanted.items()}
    real: dict[tuple[str, str], list[tuple[int, Item]]] = defaultdict(list)
    for index, record in enumerate(seed["queries"] if seed else []):
        kind, attributes = infer_structure(record["text"], spec.shop.vocab[record["category"]])
        real[(record["category"], record["type"])].append(
            (index, Item(record["category"], record["text"].strip().lower(), kind, attributes, seeded=True))
        )
    used, queries, chosen_real = set(), [], {}
    for query_type in wanted:
        group = []
        for category in CATEGORIES:
            have = []
            for index, item in real[(category, query_type)]:
                if len(have) < quota[query_type][category] and item.text not in used:
                    used.add(item.text)
                    have.append((index, item))
            fresh = _generated_queries(spec, category, query_type, quota[query_type][category] - len(have), used, rng)
            used |= {q.text for q in fresh}
            chosen_real |= dict(have)
            group += [item for _, item in have] + fresh
        weights = 1.0 / np.arange(1, len(group) + 1) ** ZIPF_EXPONENT
        weights = weights / weights.sum() * spec.shop.mix.query[query_type]  # the type as a whole carries its share of searches
        for rank, j in enumerate(rng.permutation(len(group))):
            group[j].extras = {"type": query_type, "volume": float(weights[rank])}
            queries.append(group[j])
    for number, query in enumerate(queries, start=1):
        query.id = number
    labels = {
        (chosen_real[q].id, product_ids[p]): label
        for q, p, label in (seed["labels"] if seed else [])
        if q in chosen_real and p in product_ids
    }
    return queries, labels


def attribute_match(query: Item, product_item: Item, title_match: float) -> float:
    """0 to 1: how many of the things the query asks for (the type and each named attribute) the product has.

    A real query whose type we cannot tell falls back to the title match."""
    if query.kind is None:
        return title_match
    hits = int(product_item.kind == query.kind)
    hits += sum(1 for k, v in query.attributes.items() if product_item.attributes.get(k) == v)
    return hits / (1 + len(query.attributes))


# -------------------------------------------------------------------------------------------------------------- candidates
def build_candidates(spec: Spec, products: list[Item], queries: list[Item], real_labels: dict) -> list[tuple]:
    """For each query the top candidates by simple lexical match (words of the query found in the title), with their labels."""
    limit = spec.shop.catalog.candidates_per_query
    by_id = {p.id: p for p in products}
    index = defaultdict(list)
    for p in products:
        for word in set(tokens(p.text)):
            index[word].append(p.id)
    popular = {
        c: [p.id for p in sorted((x for x in products if x.category == c), key=lambda x: (-x.extras["popularity"], x.id))]
        for c in CATEGORIES
    }
    forced = defaultdict(set)
    for query_id, product_id in real_labels:
        forced[query_id].add(product_id)

    def order(item):
        return -item[1], -by_id[item[0]].extras["popularity"], item[0]

    rows = []
    for q in queries:
        counts = Counter()
        for word in set(tokens(q.text)):
            counts.update(index.get(word, ()))
        pool = dict(counts)
        for product_id in forced[q.id]:
            pool.setdefault(product_id, 0)  # a real labeled product is always a candidate, even if no word matches
        ranked = sorted(pool.items(), key=order)
        kept = [x for x in ranked if x[0] in forced[q.id]]
        ranked = sorted(kept + [x for x in ranked if x[0] not in forced[q.id]][: max(0, limit - len(kept))], key=order)
        have = {product_id for product_id, _ in ranked}
        ranked += [(product_id, 0) for product_id in popular[q.category] if product_id not in have][: max(0, limit - len(ranked))]
        words = max(1, len(set(tokens(q.text))))
        for rank, (product_id, score) in enumerate(ranked[:limit], start=1):
            candidate = by_id[product_id]
            title_match = score / words
            label = real_labels.get((q.id, product_id))
            rows.append(
                (
                    q.id,
                    rank,
                    product_id,
                    score,
                    round(title_match, 4),
                    round(attribute_match(q, candidate, title_match), 4),
                    relevance_label(q, candidate) if label is None else label,
                )
            )
    return rows


# ------------------------------------------------------------------------------------------------------------------ build
def load_seed(spec: Spec) -> dict | None:
    path = REPO_ROOT / spec.shop.catalog.seed_file
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def build_catalog(spec: Spec, out_path: Path) -> dict:
    """Write catalog.db and return what was built. The same spec and seed always give the same content."""
    cat = spec.shop.catalog
    rng = np.random.default_rng(cat.seed)
    seed = load_seed(spec)
    products, product_ids = build_products(spec, seed, rng)
    queries, real_labels = build_queries(spec, seed, product_ids, rng)
    candidates = build_candidates(spec, products, queries, real_labels)
    seeded_products, seeded_queries = sum(p.seeded for p in products), sum(q.seeded for q in queries)
    volume = Counter()
    for q in queries:
        volume[q.extras["type"]] += q.extras["volume"]
    meta = {
        "seed": cat.seed,
        "products": len(products),
        "queries": len(queries),
        "candidates": len(candidates),
        "seed_file_used": "yes" if seed else "no",
        "seeded_products": seeded_products,
        "seeded_queries": seeded_queries,
        "seed_share_products": round(seeded_products / len(products), 4),
        "seed_share_queries": round(seeded_queries / len(queries), 4),
        "real_labels": len(real_labels),
        "candidates_per_query": cat.candidates_per_query,
        **{f"volume_share_{kind}": round(share, 4) for kind, share in sorted(volume.items())},
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_name(out_path.name + ".tmp")
    tmp.unlink(missing_ok=True)
    with sqlite3.connect(tmp) as db:
        db.executescript(SCHEMA)
        db.executemany("INSERT INTO meta VALUES (?, ?)", [(k, str(v)) for k, v in meta.items()])
        db.executemany(
            "INSERT INTO products VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            [
                (
                    p.id,
                    p.category,
                    p.kind,
                    json.dumps(p.attributes, sort_keys=True),
                    p.text,
                    p.extras["popularity"],
                    p.extras["freshness"],
                    p.extras["price"],
                    p.extras["discount"],
                    p.extras["in_stock"],
                    int(p.seeded),
                )
                for p in products
            ],
        )
        db.executemany(
            "INSERT INTO queries VALUES (?,?,?,?,?,?,?,?)",
            [
                (
                    q.id,
                    q.text,
                    q.extras["type"],
                    q.category,
                    q.kind,
                    json.dumps(q.attributes, sort_keys=True),
                    q.extras["volume"],
                    int(q.seeded),
                )
                for q in queries
            ],
        )
        db.executemany("INSERT INTO candidates VALUES (?,?,?,?,?,?,?)", candidates)
    db.close()
    os.replace(tmp, out_path)
    return meta


def catalog_digest(path: Path) -> str:
    """A hash of every row of every table, in a fixed order: two catalogs built from the same seed must have the same one."""
    digest = hashlib.sha256()
    with sqlite3.connect(path) as db:
        for table in TABLES:
            for row in db.execute(f"SELECT * FROM {table} ORDER BY rowid"):  # noqa: S608  the names come from the constant above
                digest.update(repr(row).encode())
    return digest.hexdigest()
