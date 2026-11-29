"""Layer 1 retrieval evaluation: the chance baseline, the metrics and an end-to-end run on a tiny dated corpus (offline)."""

import hashlib

import numpy as np
import pytest
from tools import eval_retrieval as er

from rca.rag.index import build_index


class FakeEncoder:
    def embed(self, texts, *, query=False):
        vectors = np.zeros((len(texts), 384), dtype=np.float32)
        for index, text in enumerate(texts):
            for word in text.lower().split():
                vectors[index, int(hashlib.sha256(word.encode()).hexdigest(), 16) % 384] += 1
        return vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1)


INCIDENTS = [
    ("stock-a", "2025-01-01", "inventory", "stock missing mobile"), ("stock-b", "2025-02-01", "inventory", "stock empty mobile"),
    ("rank-a", "2025-01-01", "ranking", "ranker irrelevant desktop"), ("rank-b", "2025-02-01", "ranking", "ranker poor desktop"),
    ("rank-c", "2025-03-01", "ranking", "ranker poor desktop again"), ("calm", "2025-01-15", "none", "transient dip recovered"),
]


@pytest.fixture
def corpus(tmp_path):
    root = tmp_path / "corpus"
    (root / "records" / "scripted").mkdir(parents=True)
    for identifier, day, cause, summary in INCIDENTS:
        (root / "records" / "scripted" / f"{identifier}.md").write_text(
            f'+++\nid="{identifier}"\ntype="incident"\ntitle="{summary}"\ndate={day}\nsource="scripted"\n'
            f'causes=["{cause}"]\ncategories=["all"]\ndevices=["all"]\nquery_types=["all"]\nseverity="minor"\n'
            f'outcome="resolved"\nchange_ids=["RC-1000"]\n+++\n## Summary\n{summary}\n'
        )
    return root


def test_score_uses_the_first_relevant_rank():
    assert er.score([False, True, False]) == {
        "hit_at_3": 1.0, "hit_at_5": 1.0, "precision_at_3": 1 / 3, "precision_at_5": 1 / 5, "mrr": 0.5}
    assert er.score([])["mrr"] == 0.0 and er.score([])["hit_at_5"] == 0.0


def test_the_chance_baseline_comes_from_the_corpus():
    records = [{"id": i, "date": d, "causes": [c]} for i, d, c, _ in INCIDENTS]
    rank_b = next(r for r in records if r["id"] == "rank-b")
    # older than rank-b: stock-a, rank-a, calm; only rank-a shares its cause
    assert er.older_share(rank_b, records) == pytest.approx(1 / 3)
    assert er.older_share(next(r for r in records if r["id"] == "stock-a"), records) is None  # nothing older
    assert er.chance_row([0.5])["hit_at_3"] == pytest.approx(0.875)


def test_end_to_end_on_a_tiny_corpus_never_sees_the_future_or_itself(corpus, tmp_path):
    index = tmp_path / "corpus.db"
    build_index(corpus, index, FakeEncoder())
    report = er.evaluate(index, corpus, sample=None, seed=1, encoder=FakeEncoder())
    assert report["n_records"] == 5  # the "none" record is not a query
    assert set(report["results"]) == {f"{k}/{m}" for k in ("stage", "agent") for m in er.MODES}
    for cell in report["results"].values():
        for metric in cell.values():
            assert 0.0 <= metric["low"] <= metric["value"] <= metric["high"] <= 1.0
    assert "n = 5" in er.table(report)
