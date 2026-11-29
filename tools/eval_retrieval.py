#!/usr/bin/env python3
"""Layer 1 of the evaluation: how well does search find useful past incidents? (no language model, read-only on the index)

    RCA_EMBEDDER=local uv run python tools/eval_retrieval.py [--sample N]

Writes docs/review/results/submitted_retrieval_eval.json (override with --out).

Leave-one-out on the corpus's own scripted incident records that name a cause. Each record is a query. The record itself and every
record dated on or after it are invisible (the search's as-of rule). A result is *relevant* when it shares at least one cause with
the query record. Reported per search mode (keyword, vector, hybrid) and per query kind:
  * "stage": the query the design intends, built from the funnel stage that fell (`similar_incident_query([stage])`);
  * "agent": the query the investigator sends today, which carries no stage (`similar_incident_query([])`).
Metrics: hit@3, hit@5 (at least one relevant result in the top k), precision@3, precision@5 and MRR over the top 5, each with
a 95% bootstrap interval, and a random-pick baseline computed from the corpus itself. The local and the hosted encoder give
the same vectors (cosine 1.0 on a check), so the local one is the default and spares the shared endpoint's quota. The records
are scripted
(`corpus/PROVENANCE.md`): these numbers describe this corpus, not real incidents.
"""

import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODES = ("keyword", "vector", "hybrid")
TOP = 5


def causes_of(record: dict) -> set[str]:
    return set(record.get("causes", ())) - {"none"}


def older_share(record: dict, records: list[dict]) -> float | None:
    """The share of older, different incidents that share a cause with `record`: the chance a random older pick is relevant."""
    older = [r for r in records if r["id"] != record["id"] and str(r["date"]) < str(record["date"])]
    return sum(bool(causes_of(r) & causes_of(record)) for r in older) / len(older) if older else None


def chance_row(shares: list[float]) -> dict:
    """Expected values for a random pick, averaged over the query records (independent draws, so approximate)."""
    mean = lambda values: sum(values) / len(values) if values else None  # noqa: E731
    return {
        "precision": mean(shares),
        "hit_at_3": mean([1 - (1 - p) ** 3 for p in shares]),
        "hit_at_5": mean([1 - (1 - p) ** 5 for p in shares]),
        "mrr": mean([sum(p * (1 - p) ** (r - 1) / r for r in range(1, TOP + 1)) for p in shares]),
    }


def score(relevant_flags: list[bool]) -> dict:
    first = next((i for i, flag in enumerate(relevant_flags, 1) if flag), None)
    flags = (relevant_flags + [False] * TOP)[:TOP]
    return {
        "hit_at_3": float(any(flags[:3])), "hit_at_5": float(any(flags[:5])),
        "precision_at_3": sum(flags[:3]) / 3, "precision_at_5": sum(flags[:5]) / 5,
        "mrr": 1 / first if first else 0.0,
    }


def evaluate(index: Path, corpus: Path, *, sample: int | None, seed: int, encoder) -> dict:
    from rca.rag.evaluate import _query, _records
    from rca.rag.queries import similar_incident_query
    from rca.rag.search import search_docs
    from rca.rag.stats import bootstrap_mean

    records = _records(corpus)["scripted"]
    queryable = [r for r in records if causes_of(r)]
    if sample and sample < len(queryable):
        queryable = random.Random(f"{seed}:retrieval").sample(queryable, sample)
    by_id = {r["id"]: causes_of(r) for r in records}
    shares = [s for s in (older_share(r, records) for r in queryable) if s is not None]
    queries = {"stage": _query, "agent": lambda record: similar_incident_query([])}
    out: dict = {"n_records": len(queryable), "n_with_stage": sum("stage" in (r.get("facts") or {}) for r in queryable),
                 "chance": chance_row(shares), "results": {}}
    for kind, make_query in queries.items():
        for mode in MODES:
            rows = []
            for record in queryable:
                found = search_docs(make_query(record), as_of=record["date"], db_path=index, document_type="incident",
                                    exclude_id=record["id"], mode=mode, limit=TOP, budget=2000, encoder=encoder)
                if found["status"] == "error":
                    raise RuntimeError(f"{kind}/{mode}/{record['id']}: {found['message']}")
                rows.append(score([bool(causes_of(record) & by_id.get(item["id"], set())) for item in found["results"]]))
            cell = {}
            for metric in rows[0]:
                interval = bootstrap_mean([row[metric] for row in rows]).as_dict()
                cell[metric] = {"value": interval["point"], "low": interval["low"], "high": interval["high"]}
            out["results"][f"{kind}/{mode}"] = cell
    return out


def table(report: dict) -> str:
    lines = [f"n = {report['n_records']} scripted records with a cause ({report['n_with_stage']} carry a stage); chance: "
             + ", ".join(f"{k} {v:.3f}" for k, v in report["chance"].items() if v is not None), "",
             "| query / mode | hit@3 | hit@5 | precision@3 | precision@5 | MRR |", "|---|---|---|---|---|---|"]
    for name, cell in report["results"].items():
        lines.append(f"| {name} | " + " | ".join(
            f"{cell[m]['value']:.2f} [{cell[m]['low']:.2f}, {cell[m]['high']:.2f}]"
            for m in ("hit_at_3", "hit_at_5", "precision_at_3", "precision_at_5", "mrr")) + " |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--index", type=Path, default=ROOT / "data" / "corpus.db")
    parser.add_argument("--corpus", type=Path, default=ROOT / "corpus")
    parser.add_argument("--sample", type=int, default=None, help="evaluate a random sample of this many records (default: all)")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "review" / "results" / "submitted_retrieval_eval.json")
    args = parser.parse_args(argv)
    from rca.rag.embed import default_encoder

    report = evaluate(args.index, args.corpus, sample=args.sample, seed=args.seed, encoder=default_encoder())
    report["data_label"] = "scripted corpus (473 documents); leave-one-out on its own incident records; not real incidents"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(table(report))
    print(f"\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
