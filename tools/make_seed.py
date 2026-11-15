"""Extract the public-data seed for the catalog (plan step 1): real queries, product titles and relevance labels.

A DEVELOPER tool, not used at run time: it needs `pyarrow` (a dev dependency) and the downloaded files, and writes the
small committed file spec/seed/seed.json that `rca build-catalog` reads. The catalog build itself never uses the network.

Sources: Amazon ESCI (Apache-2.0; labels Exact 3, Substitute 2, Complement 1, Irrelevant 0) and Wayfair WANDS (MIT, strong
for Home; Exact 3, Partial 1, Irrelevant 0). Items are mapped into the five categories with short keyword lists; whatever
does not fit is dropped. Prices are not in either data set, so the catalog gives seeded products synthetic prices.

    uv run python tools/make_seed.py --src /tmp/seed-src
where --src holds wands_query.csv, wands_product.csv, wands_label.csv, esci_examples.parquet and esci_products.parquet.
"""

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow.compute as pc
import pyarrow.parquet as pq

from rca.core.spec import load_spec

CATEGORY_WORDS = {
    "home": """sofa couch rug rugs lamp curtain curtains pillow pillows mattress bookshelf table desk chair chairs bed nightstand
        dresser shelf vase mirror sheets duvet blanket towel cabinet stool ottoman bench headboard wardrobe chandelier cushion
        basket candle""",
    "apparel": """shirt tshirt jeans dress hoodie sneakers shoes jacket coat socks leggings sweater shorts pants skirt boots
        sandals cardigan polo bra underwear scarf hat gloves""",
    "electronics": """laptop headphones earbuds charger cable usb hdmi monitor camera speaker bluetooth wireless keyboard mouse
        tablet phone smartwatch router tv television battery adapter webcam printer""",
    "beauty": """shampoo conditioner lipstick moisturizer serum sunscreen perfume mascara lotion foundation polish cleanser makeup
        cream eyeliner concealer toner deodorant""",
    "toys": "toy toys puzzle lego doll plush boardgame figure blocks stuffed playset robot",
}
WANDS_HOME_TOP_LEVELS = {
    "Furniture",
    "Home Improvement",
    "Décor & Pillows",
    "Outdoor",
    "Storage & Organization",
    "Lighting",
    "Rugs",
    "Bed & Bath",
    "Kitchen & Tabletop",
}
WANDS_LABELS = {"Exact": 3, "Partial": 1, "Irrelevant": 0}
ESCI_LABELS = {"E": 3, "S": 2, "C": 1, "I": 0}
MAX_QUERY_CHARS, MAX_QUERY_WORDS = 60, 8
WORDS = re.compile(r"[a-z0-9]+")


def words(text: str) -> list[str]:
    return WORDS.findall(text.lower().replace("-", ""))


def category_of(text: str) -> str | None:
    """The category whose keywords the text matches most; a tie, or no match, means it does not fit."""
    tokens = set(words(text))
    hits = Counter({c: len(tokens & set(keywords.split())) for c, keywords in CATEGORY_WORDS.items()})
    ranked = hits.most_common(2)
    if ranked[0][1] == 0 or (len(ranked) > 1 and ranked[0][1] == ranked[1][1]):
        return None
    return ranked[0][0]


def query_type(text: str) -> str:
    return {1: "head", 2: "torso"}.get(len(words(text)), "tail")


def usable_query(text: str) -> bool:
    return text.isascii() and 0 < len(text) <= MAX_QUERY_CHARS and len(text.split()) <= MAX_QUERY_WORDS


def order(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()  # a fixed, arbitrary order, so the selection is reproducible


def read_wands(src: Path):
    """(queries, products): queries {text: [(product key, label)]}, products {key: {title, category, ...}}."""
    products = {}
    with open(src / "wands_product.csv", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            top = row["category hierarchy"].split(" / ")[0]
            category = (
                "home"
                if top in WANDS_HOME_TOP_LEVELS
                else ("toys" if top == "Baby & Kids" and category_of(row["product_name"]) == "toys" else None)
            )
            if category:
                products[row["product_id"]] = {"title": row["product_name"], "brand": "", "color": "", "category": category}
    texts = {}
    with open(src / "wands_query.csv", encoding="utf-8", newline="") as f:
        texts = {row["query_id"]: row["query"].strip() for row in csv.DictReader(f, delimiter="\t")}
    queries = defaultdict(list)
    with open(src / "wands_label.csv", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if row["product_id"] in products and row["query_id"] in texts:
                queries[texts[row["query_id"]]].append((f"wands:{row['product_id']}", WANDS_LABELS[row["label"]]))
    return queries, {f"wands:{k}": v for k, v in products.items()}


def read_esci_queries(src: Path):
    table = pq.read_table(
        src / "esci_examples.parquet",
        columns=["query", "product_id", "product_locale", "esci_label", "small_version"],
        filters=(pc.field("product_locale") == "us") & (pc.field("small_version") == 1),
    )
    queries = defaultdict(list)
    for query, product_id, label in zip(
        table["query"].to_pylist(), table["product_id"].to_pylist(), table["esci_label"].to_pylist(), strict=True
    ):
        queries[query.strip()].append((f"esci:{product_id}", ESCI_LABELS[label]))
    return queries


def read_esci_products(src: Path, keys: set[str]) -> dict:
    ids = [k.split(":", 1)[1] for k in keys]
    table = pq.read_table(
        src / "esci_products.parquet",
        columns=["product_id", "product_title", "product_brand", "product_color", "product_locale"],
        filters=(pc.field("product_locale") == "us") & pc.field("product_id").isin(ids),
    )
    return {
        f"esci:{r['product_id']}": {
            "title": r["product_title"] or "",
            "brand": r["product_brand"] or "",
            "color": r["product_color"] or "",
        }
        for r in table.to_pylist()
    }


def allocate(total: int, shares: dict[str, float]) -> dict[str, int]:
    """Split a total over the shares with the largest-remainder rule, so the parts add up exactly."""
    raw = {k: total * v for k, v in shares.items()}
    out = {k: int(v) for k, v in raw.items()}
    for k in sorted(raw, key=lambda k: raw[k] - out[k], reverse=True)[: total - sum(out.values())]:
        out[k] += 1
    return out


def build(src: Path) -> dict:
    spec = load_spec()
    cat = spec.shop.catalog
    share = cat.seed_share
    quota_by_type = {
        "head": round(cat.queries_head * share),
        "torso": round(cat.queries_torso * share),
        "tail": round(cat.queries_tail * share),
    }
    quota = {t: allocate(n, spec.shop.mix.category) for t, n in quota_by_type.items()}  # type -> category -> seeded queries
    product_cap = round(cat.products_per_category * share)
    # labeled products to keep per query: spread the category's product budget over its queries
    # (at least one relevant and one irrelevant)
    per_query = {c: max(2, round(product_cap / sum(quota[t][c] for t in quota))) for c in spec.shop.mix.category}

    wands_queries, wands_products = read_wands(src)
    esci_queries = read_esci_queries(src)
    # candidate queries: (text, source, labeled products), the category taken from the products' own category where known
    pools: dict[tuple[str, str], list] = defaultdict(list)
    for source, queries in (("wands", wands_queries), ("esci", esci_queries)):
        for text, labeled in queries.items():
            if usable_query(text):
                category = category_of(text)
                if category and any(label >= 1 for _, label in labeled):
                    pools[(category, query_type(text))].append((text, source, labeled))
    for pool in pools.values():
        pool.sort(key=lambda item: order(item[0]))

    chosen = []
    for (category, qtype), pool in sorted(pools.items()):
        chosen += [(category, qtype, *item) for item in pool[: quota[qtype][category] * 3]]  # a margin: some drop out below
    esci_keys = {key for _, _, _, source, labeled in chosen if source == "esci" for key, _ in labeled}
    products = {**wands_products, **read_esci_products(src, esci_keys)}

    out_products, index = [], {}
    out_queries, out_labels = [], []
    taken = Counter()
    used = Counter()
    for category, qtype, text, source, labeled in sorted(chosen, key=lambda c: (c[0], c[1], order(c[2]))):
        if taken[(category, qtype)] >= quota[qtype][category]:
            continue
        known = [
            (k, label)
            for k, label in labeled
            if k in products and (k in index or products[k].get("category", category) == category)
        ]
        relevant = sorted(((k, label) for k, label in known if label >= 1), key=lambda kl: (-kl[1], kl[0]))
        other = next(((k, label) for k, label in sorted(known) if label == 0), None)
        picks = relevant[: per_query[category] - 1] + ([other] if other else [])
        new = [k for k, _ in picks if k not in index]
        if not relevant or used[category] + len(new) > product_cap:
            continue
        for key in new:
            index[key] = len(out_products)
            used[category] += 1
            record = products[key]
            out_products.append(
                {
                    "key": key,
                    "title": record["title"],
                    "brand": record["brand"],
                    "color": record["color"],
                    "category": category,
                    "source": key.split(":")[0],
                }
            )
        out_queries.append({"text": text, "category": category, "type": qtype, "source": source})
        out_labels += [[len(out_queries) - 1, index[k], label] for k, label in picks]
        taken[(category, qtype)] += 1
    return {
        "about": "Seed for the demo catalog: real queries, product titles and relevance labels. See NOTICE.md for the licences.",
        "sources": {"esci": "Amazon ESCI, Apache-2.0", "wands": "Wayfair WANDS, MIT"},
        "queries": out_queries,
        "products": out_products,
        "labels": out_labels,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--src", required=True, type=Path)
    parser.add_argument("--out", type=Path, default=Path("spec/seed/seed.json"))
    args = parser.parse_args()
    seed = build(args.src)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(seed, ensure_ascii=True, indent=None, separators=(",", ":")) + "\n", encoding="utf-8")
    by = Counter((q["category"], q["type"]) for q in seed["queries"])
    print(f"wrote {args.out}: {len(seed['queries'])} queries, {len(seed['products'])} products, {len(seed['labels'])} labels")
    for category in CATEGORY_WORDS:
        print(
            f"  {category:12} queries head {by[(category, 'head')]:3} torso {by[(category, 'torso')]:3} "
            f"tail {by[(category, 'tail')]:3}; "
            f"products {sum(1 for p in seed['products'] if p['category'] == category)}"
        )


if __name__ == "__main__":
    main()
