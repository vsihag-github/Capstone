"""Retrieval evaluation v2 (EVAL_PLAN 2.2): precision@k, recall@k, MRR, success@k, per-query chance baseline, bootstrap intervals.

The old ``evaluate.py`` stays as it is; its hit@k is kept here as ``success@k`` so the old number is a sub-result of the new run.
Queries without a cause have no relevance set, so they are a separate cohort and never count as automatic misses.
All data are synthetic; a score describes this generator and this corpus, not real incidents.

Query file (JSONL, one RetrievalQuery per line)::

    {"query_id": "q001", "text": "...", "as_of": "2026-10-01", "cohort": "structured", "relevant_ids": ["inc-0042", "rb-latency"]}
"""

import json
import sqlite3
import tomllib
from collections.abc import Callable, Sequence
from math import comb
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from rca.rag import stats
from rca.rag.embed import BGEEncoder, RemoteEncoder
from rca.rag.search import search_docs

KS = (3, 5)
DEPTH = 10  # ranks read per query (MRR looks this deep)
COHORTS = ("structured", "symptom", "free_written")
Reranker = Callable[[str, list[dict]], list[str]]  # (query, candidate results) -> document ids, best first


class RetrievalQuery(BaseModel):
    query_id: str
    text: str
    as_of: str  # exclusive cutoff, as for search_docs
    cohort: Literal["structured", "symptom", "free_written"] = "structured"
    relevant_ids: list[str] = Field(default_factory=list)
    cause_less: bool = False  # the incident has no cause in the catalog: there is no relevance set
    exclude_id: str | None = None  # leave-one-out
    document_type: str | None = None  # None searches every document type
    anchor_split: Literal["dev", "heldout"] | None = None  # the gold incident's split; held-out anchors are report-only


POLICY_FILE = Path(__file__).resolve().parents[3] / "spec" / "scoring_policy.toml"


class TuningRefused(ValueError):
    """A tuning command was given held-out-anchored queries (scoring policy rule 9: those numbers are report-only)."""


def heldout_report_only(policy_file: Path = POLICY_FILE) -> bool:
    """The switch ``[retrieval] heldout_report_only`` of the scoring policy (read here: `rca.rag` may not import the harness)."""
    if not Path(policy_file).is_file():
        return True
    switches = tomllib.loads(Path(policy_file).read_text(encoding="utf-8")).get("retrieval", {})
    return bool(switches.get("heldout_report_only", True))


def refuse_heldout_for_tuning(queries: Sequence[RetrievalQuery], policy_file: Path = POLICY_FILE) -> None:
    """Refuse held-out-anchored queries in any command that chooses settings (the ablation, any tuning loop)."""
    if not heldout_report_only(policy_file):
        return
    held = sorted(q.query_id for q in queries if q.anchor_split == "heldout")
    if held:
        raise TuningRefused(f"{len(held)} held-out-anchored queries (e.g. {held[0]}) may not be used for tuning; use dev anchors")


def load_queries(path: Path) -> list[RetrievalQuery]:
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return [RetrievalQuery.model_validate(json.loads(line)) for line in lines if line.strip()]


# --- the pool and the chance baseline ----------------------------------------

def pool_ids(index_path: Path, query: RetrievalQuery) -> list[str]:
    """Every document the search may return for this query: dated before the cutoff, of the type asked, not the query's own."""
    sql, params = "SELECT id FROM docs WHERE date < ?", [query.as_of]
    if query.document_type:
        sql, params = sql + " AND type = ?", [*params, query.document_type]
    if query.exclude_id:
        sql, params = sql + " AND id != ?", [*params, query.exclude_id]
    with sqlite3.connect(f"file:{Path(index_path).resolve()}?mode=ro", uri=True) as db:
        return [row[0] for row in db.execute(sql + " ORDER BY id", params)]


def chance_baseline(pool: int, relevant: int, ks: Sequence[int] = KS, depth: int = DEPTH) -> dict[str, float]:
    """Expected score of uniform random retrieval over `pool` documents, `relevant` of them relevant (exact, hypergeometric).

    success@k = 1 - C(N-R, k) / C(N, k); precision@k = R / N; recall@k = k / N (for N >= k); MRR over the first `depth` ranks.
    """
    if pool <= 0 or relevant <= 0:
        return {}
    relevant = min(relevant, pool)
    values: dict[str, float] = {}
    for k in ks:
        top = min(k, pool)
        values[f"success@{k}"] = 1.0 - comb(pool - relevant, top) / comb(pool, top)
        values[f"precision@{k}"] = top * relevant / pool / k  # equals R / N once the pool holds k documents
        values[f"recall@{k}"] = top / pool
    total = comb(pool, relevant)
    values["mrr"] = sum(comb(pool - rank, relevant - 1) / total / rank for rank in range(1, min(depth, pool - relevant + 1) + 1))
    return values


# --- one ranking ----------------------------------------

def score_ranking(ranked: Sequence[str], relevant: set[str], ks: Sequence[int] = KS, depth: int = DEPTH) -> dict[str, float]:
    """precision@k, recall@k, success@k and the reciprocal rank of one ranked list of document ids."""
    values: dict[str, float] = {}
    for k in ks:
        hits = sum(1 for doc in ranked[:k] if doc in relevant)
        values[f"precision@{k}"] = hits / k
        values[f"recall@{k}"] = hits / len(relevant)
        values[f"success@{k}"] = 1.0 if hits else 0.0
    first = next((rank for rank, doc in enumerate(ranked[:depth], 1) if doc in relevant), None)
    values["mrr"] = 1.0 / first if first else 0.0
    return values


def retrieve(
    index_path: Path, query: RetrievalQuery, mode: str, *, encoder: BGEEncoder | RemoteEncoder | None = None,
    reranker: Reranker | None = None, depth: int = DEPTH,
) -> list[dict]:
    """The ranked documents (search_docs results, best first). Raises on a retrieval error rather than scoring it as a miss."""
    result = search_docs(
        query.text, as_of=query.as_of, db_path=index_path, document_type=query.document_type, exclude_id=query.exclude_id,
        mode=mode, limit=depth, budget=10**6, encoder=encoder,
    )
    if result["status"] == "error":
        raise RuntimeError(f"{query.query_id}/{mode}: {result['message']}")
    for item in result["results"]:
        if item["date"] >= query.as_of or item["id"] == query.exclude_id:
            raise ValueError(f"retrieval leaked a future or own record: {item['id']}")
    results = result["results"]
    if reranker is not None and results:
        order = reranker(query.text, results)
        by_id = {item["id"]: item for item in results}
        listed = [by_id[doc] for doc in dict.fromkeys(order) if doc in by_id]
        results = listed + [item for item in results if item["id"] not in order]
    return results


# --- a configuration over all queries ----------------------------------------

def evaluate_config(
    index_path: Path, queries: Sequence[RetrievalQuery], mode: str, *, encoder: BGEEncoder | RemoteEncoder | None = None,
    reranker: Reranker | None = None,
) -> list[dict]:
    """Per-query rows: ranked ids, scores and the chance baseline. Cause-less queries are kept apart (no scores)."""
    rows = []
    for query in queries:
        ranked = [item["id"] for item in retrieve(index_path, query, mode, encoder=encoder, reranker=reranker)]
        row = {"query_id": query.query_id, "cohort": "cause_less" if query.cause_less else query.cohort, "ranked": ranked}
        relevant = set(query.relevant_ids)
        if not query.cause_less and relevant:
            pool = pool_ids(index_path, query)
            relevant &= set(pool)
            row.update(scores=score_ranking(ranked, relevant), chance=chance_baseline(len(pool), len(relevant)),
                       n_relevant=len(relevant), pool=len(pool))
        rows.append(row)
    return rows


def summarise(rows: list[dict], ks: Sequence[int] = KS) -> dict:
    """Mean and bootstrap interval of every metric per cohort and over all queries with a relevance set; cause-less on its own."""
    metrics = [*(f"{name}@{k}" for k in ks for name in ("precision", "recall", "success")), "mrr"]
    scored = [row for row in rows if "scores" in row]
    report: dict = {"cohorts": {}}
    groups = {"all_with_cause": scored, **{c: [r for r in scored if r["cohort"] == c] for c in COHORTS}}
    for name, group in groups.items():
        if not group:
            continue
        entry = {"n": len(group), "metrics": {}}
        for metric in metrics:
            values = [row["scores"][metric] for row in group]
            chance = [row["chance"][metric] for row in group]
            interval = stats.bootstrap_mean(values)
            entry["metrics"][metric] = {**interval.as_dict(), "chance": sum(chance) / len(chance)}
        entry["recall@5_above_chance"] = _above_chance(entry["metrics"], "recall@5")
        report["cohorts"][name] = entry
    cause_less = [row for row in rows if row["cohort"] == "cause_less"]
    report["cause_less"] = {
        "n": len(cause_less), "relevance": "none (no cause in the catalog)",
        "returned_any": sum(1 for r in cause_less if r["ranked"]),
    }
    return report


def _above_chance(metrics: dict, name: str) -> bool | None:
    entry = metrics.get(name)
    return None if not entry or entry["low"] is None else entry["low"] > entry["chance"]


def per_query_metric(rows: list[dict], metric: str) -> dict[str, float]:
    return {row["query_id"]: row["scores"][metric] for row in rows if "scores" in row}


def compare(rows_a: list[dict], rows_b: list[dict], metric: str = "mrr", *, minimum: float = 0.10) -> dict:
    """Paired bootstrap of a - b over the queries both have. A difference is claimed only if its interval excludes 0 and it is at
    least `minimum` (EVAL_PLAN: differences under 0.10 are not claimed at n = 80). McNemar applies to success@k."""
    first, second = per_query_metric(rows_a, metric), per_query_metric(rows_b, metric)
    ids = sorted(first.keys() & second.keys())
    a, b = [first[i] for i in ids], [second[i] for i in ids]
    interval = stats.paired_bootstrap(a, b)
    result = {"metric": metric, "n_pairs": len(ids), "difference": interval.as_dict()}
    if interval.point is not None:
        result["claim"] = "a better" if interval.low > 0 and interval.point >= minimum else (
            "b better" if interval.high < 0 and -interval.point >= minimum else "not claimed")
    if metric.startswith("success@"):
        result["mcnemar"] = stats.mcnemar_exact([x > 0 for x in a], [y > 0 for y in b])
    return result


# --- relevance sets by code ----------------------------------------

def cause_overlap_relevant(index_path: Path, query: RetrievalQuery, causes: Sequence[str]) -> list[str]:
    """The old evaluator's rule: every older, other incident that shares at least one cause (the `none` cause never counts)."""
    wanted = set(causes) - {"none"}
    sql, params = "SELECT id, causes FROM docs WHERE type = 'incident' AND date < ?", [query.as_of]
    with sqlite3.connect(f"file:{Path(index_path).resolve()}?mode=ro", uri=True) as db:
        rows = db.execute(sql + " ORDER BY id", params).fetchall()
    return [doc for doc, raw in rows if doc != query.exclude_id and wanted & set(json.loads(raw))]


def capped_gold(
    index_path: Path, causes: Sequence[str], as_of: str, *, exclude_id: str | None = None, facts: Sequence[str] = (), cap: int = 5
) -> list[str]:
    """The plan's gold set, capped so recall@5 can reach 1: the runbook(s) for the cause, then the nearest same-cause incidents by
    overlap of categories, devices and query types with `facts` (Jaccard, newer first on ties). At most `cap` documents."""
    wanted, near = set(causes) - {"none"}, set(facts)
    with sqlite3.connect(f"file:{Path(index_path).resolve()}?mode=ro", uri=True) as db:
        rows = db.execute("SELECT id, type, date, causes, categories, devices, query_types, metadata FROM docs WHERE date < ?",
                          [as_of]).fetchall()
    runbooks, incidents = [], []
    for doc, kind, day, raw_causes, cats, devs, qts, meta in rows:
        if doc == exclude_id:
            continue
        if kind == "runbook" and json.loads(meta).get("cause") in wanted:
            runbooks.append(doc)
        elif kind == "incident" and wanted & set(json.loads(raw_causes)):
            have = {*json.loads(cats), *json.loads(devs), *json.loads(qts)}
            score = len(have & near) / len(have | near) if have | near else 0.0
            incidents.append((-score, _invert(day), doc))
    ranked = [doc for _, _, doc in sorted(incidents)]
    return sorted(runbooks)[:cap] + ranked[: max(0, cap - len(runbooks))]


def _invert(day: str) -> str:
    return "".join(chr(255 - ord(c)) for c in day)  # newer first when sorted ascending
