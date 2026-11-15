"""`rca build-catalog` builds catalog.db to the numbers the plan gives, and the same seed gives the same catalog (plan step 1)."""

import json
import shutil
import sqlite3

import pytest

from rca import cli
from rca.core.spec import load_spec
from rca.shop import catalog
from rca.shop.catalog import build_catalog, catalog_digest

SMALL = {
    "products": 1500,
    "products_per_category": 300,
    "distinct_queries": 500,
    "queries_head": 15,
    "queries_torso": 85,
    "queries_tail": 400,
    "candidates_per_query": 50,
}


def small_spec(**changes):
    spec = load_spec()
    shop_catalog = spec.shop.catalog.model_copy(update={**SMALL, **changes})
    return spec.model_copy(update={"shop": spec.shop.model_copy(update={"catalog": shop_catalog})})


def rows(path, sql, *args):
    with sqlite3.connect(path) as db:
        return db.execute(sql, args).fetchall()


@pytest.fixture(scope="module")
def full(tmp_path_factory):
    """The real catalog, built twice from the same seed."""
    folder = tmp_path_factory.mktemp("catalogs")
    spec = load_spec()
    meta = build_catalog(spec, folder / "a.db")
    build_catalog(spec, folder / "b.db")
    return folder / "a.db", folder / "b.db", meta


def test_there_are_10000_products_2000_in_each_category(full):
    a, _, _ = full
    assert rows(a, "SELECT COUNT(*) FROM products")[0][0] == 10000
    assert dict(rows(a, "SELECT category, COUNT(*) FROM products GROUP BY category")) == dict.fromkeys(
        ("home", "beauty", "apparel", "toys", "electronics"), 2000
    )


def test_there_are_5000_distinct_queries_in_the_planned_types(full):
    a, _, _ = full
    assert rows(a, "SELECT COUNT(DISTINCT text) FROM queries")[0][0] == 5000
    assert dict(rows(a, "SELECT type, COUNT(*) FROM queries GROUP BY type")) == {"head": 150, "torso": 850, "tail": 4000}


def test_head_torso_and_tail_carry_50_30_and_20_percent_of_searches(full):
    a, _, _ = full
    share = dict(rows(a, "SELECT type, SUM(volume) FROM queries GROUP BY type"))
    assert share["head"] == pytest.approx(0.50, abs=0.02) and share["torso"] == pytest.approx(0.30, abs=0.02)
    assert share["tail"] == pytest.approx(0.20, abs=0.02)
    assert sum(share.values()) == pytest.approx(1.0)


def test_queries_follow_the_category_mix(full):
    a, _, _ = full
    by_category = dict(rows(a, "SELECT category, COUNT(*) FROM queries GROUP BY category"))
    for category, expected in {"home": 0.30, "apparel": 0.25, "electronics": 0.20, "beauty": 0.15, "toys": 0.10}.items():
        assert by_category[category] / 5000 == pytest.approx(expected, abs=0.002)


def test_every_query_has_200_candidates_with_labels_0_to_3(full):
    a, _, _ = full
    assert rows(a, "SELECT MIN(n), MAX(n) FROM (SELECT COUNT(*) n FROM candidates GROUP BY query_id)") == [(200, 200)]
    assert {r[0] for r in rows(a, "SELECT DISTINCT label FROM candidates")} == {0, 1, 2, 3}


def test_a_plain_type_query_has_its_exact_matches_first(full):
    a, _, _ = full
    first = rows(
        a,
        "SELECT p.type, c.label FROM candidates c JOIN products p ON p.id = c.product_id JOIN queries q ON q.id = c.query_id "
        "WHERE q.text = 'sofa' AND c.rank <= 20",
    )
    assert all(kind == "sofa" and label == 3 for kind, label in first)


def test_the_shop_numbers_come_from_the_spec(full):
    a, _, _ = full
    assert rows(a, "SELECT AVG(in_stock) FROM products")[0][0] == pytest.approx(0.95, abs=0.01)
    assert rows(a, "SELECT AVG(discount > 0) FROM products")[0][0] == pytest.approx(0.15, abs=0.01)
    discounts = [d for (d,) in rows(a, "SELECT discount FROM products WHERE discount > 0")]
    assert min(discounts) >= 0.10 and max(discounts) <= 0.30
    median = sorted(p for (p,) in rows(a, "SELECT price FROM products WHERE category = 'electronics'"))[1000]
    assert median == pytest.approx(120, rel=0.08)


def test_about_a_fifth_of_products_and_queries_are_real(full):
    _, _, meta = full
    assert meta["seed_file_used"] == "yes"
    assert 0.15 <= float(meta["seed_share_products"]) <= 0.25 and 0.15 <= float(meta["seed_share_queries"]) <= 0.25
    assert meta["seed"] == 20261114 and meta["real_labels"] > 1000


def test_real_labels_are_kept(full):
    a, _, _ = full
    seed = json.loads((catalog.REPO_ROOT / "spec/seed/seed.json").read_text())
    kept = rows(a, "SELECT COUNT(*) FROM candidates c JOIN queries q ON q.id = c.query_id WHERE q.seeded = 1 AND c.label = 3")[0][
        0
    ]
    assert kept >= sum(1 for _, _, label in seed["labels"] if label == 3) * 0.8


def test_a_rerun_with_the_same_seed_gives_an_identical_catalog(full):
    a, b, _ = full
    assert catalog_digest(a) == catalog_digest(b)


def test_the_digest_notices_a_changed_row(full, tmp_path):
    a, _, _ = full
    copy = tmp_path / "copy.db"
    shutil.copy(a, copy)
    with sqlite3.connect(copy) as db:
        db.execute("UPDATE products SET price = price + 1 WHERE id = 1")
    assert catalog_digest(copy) != catalog_digest(a)


def test_a_different_seed_gives_a_different_catalog(tmp_path):
    one, two = tmp_path / "one.db", tmp_path / "two.db"
    build_catalog(small_spec(seed=1), one)
    build_catalog(small_spec(seed=2), two)
    assert catalog_digest(one) != catalog_digest(two)


def test_the_same_small_build_twice_is_identical(tmp_path):
    one, two = tmp_path / "one.db", tmp_path / "two.db"
    build_catalog(small_spec(), one)
    build_catalog(small_spec(), two)
    assert catalog_digest(one) == catalog_digest(two)


def test_without_the_seed_file_everything_is_generated_and_the_meta_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr(catalog, "REPO_ROOT", tmp_path)  # no spec/seed/seed.json under it
    meta = build_catalog(small_spec(), tmp_path / "plain.db")
    assert meta["seed_file_used"] == "no" and meta["seeded_products"] == 0 and meta["seeded_queries"] == 0
    assert rows(tmp_path / "plain.db", "SELECT COUNT(*) FROM products WHERE seeded = 1")[0][0] == 0
    assert rows(tmp_path / "plain.db", "SELECT COUNT(*) FROM products")[0][0] == 1500


def test_the_build_leaves_no_half_written_file_behind(tmp_path):
    target = tmp_path / "nested" / "catalog.db"
    build_catalog(small_spec(), target)
    assert target.exists() and not list(target.parent.glob("*.tmp"))


def test_the_command_writes_the_catalog_and_reports_the_seed_share(tmp_path, capsys):
    target = tmp_path / "from-cli.db"
    assert cli.main(["build-catalog", "--out", str(target)]) == 0
    out = capsys.readouterr().out
    assert (
        "10000 products, 5000 queries, 1000000 candidates" in out and "seeded share from public data" in out and target.exists()
    )
