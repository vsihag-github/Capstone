"""Ablation runner: keyword / vector / hybrid x chunking A / B x rerank / none (EVAL_PLAN 2.2), over the fixed query file.

    python -m rca.rag.ablation --queries data/eval/gold/retrieval_queries.jsonl --corpus corpus \
        --out data/eval/retrieval_ablation.json

The primary comparison is declared in advance: hybrid versus the better single mode, on MRR, chunking A, no rerank
(paired bootstrap over queries; exact McNemar on success@5). Every other comparison is exploratory: an interval, no p-value.
Reranking needs the live model endpoint and is skipped unless asked for (`--rerank`); the other cells are offline.
"""

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

from rca.rag import eval_v2
from rca.rag.embed import BGEEncoder, RemoteEncoder, default_encoder
from rca.rag.eval_v2 import Reranker, RetrievalQuery
from rca.rag.index import build_index

MODES = ("keyword", "vector", "hybrid")
BASELINE = ("hybrid", "A", False)


def cell_name(mode: str, chunking: str, rerank: bool) -> str:
    return f"{mode}/{chunking}/{'rerank' if rerank else 'none'}"


def run_ablation(
    indexes: dict[str, Path], queries: Sequence[RetrievalQuery], *, encoder: BGEEncoder | RemoteEncoder | None = None,
    reranker: Reranker | None = None, modes: Sequence[str] = MODES,
) -> dict:
    """Evaluate every cell; `indexes` maps a chunking ("A", "B") to its index file. A cell without index or reranker is absent.

    The ablation chooses settings, so it is a tuning command: held-out-anchored gold queries are refused (policy rule 9)."""
    eval_v2.refuse_heldout_for_tuning(queries)
    rows: dict[str, list[dict]] = {}
    for chunking, index_path in sorted(indexes.items()):
        for mode in modes:
            for rerank in (False, True):
                if rerank and reranker is None:
                    continue
                rows[cell_name(mode, chunking, rerank)] = eval_v2.evaluate_config(
                    index_path, queries, mode, encoder=encoder, reranker=reranker if rerank else None
                )
    report: dict = {
        "data_label": "synthetic corpus and queries; scores describe this generator, not real incidents",
        "n_queries": len(queries), "cells": {name: eval_v2.summarise(value) for name, value in rows.items()},
    }
    report["primary"] = primary_comparison(rows)
    base = cell_name(*BASELINE)
    report["exploratory"] = [
        {"cell": name, "vs": base, **eval_v2.compare(value, rows[base], "mrr"), "exploratory": True}
        for name, value in rows.items() if name != base and base in rows
    ]
    return report


def primary_comparison(rows: dict[str, list[dict]]) -> dict | None:
    """Hybrid versus the better single mode on MRR (chunking A, no rerank), declared before the data were seen."""
    singles = {m: rows.get(cell_name(m, "A", False)) for m in ("keyword", "vector")}
    hybrid = rows.get(cell_name("hybrid", "A", False))
    if hybrid is None or any(value is None for value in singles.values()):
        return None
    mean = {m: _mean_mrr(value) for m, value in singles.items()}
    best = max(mean, key=lambda m: (mean[m], m))
    return {
        "hybrid": cell_name("hybrid", "A", False), "better_single": cell_name(best, "A", False), "declared_in_advance": True,
        "mrr": eval_v2.compare(hybrid, singles[best], "mrr"),
        "success@5": eval_v2.compare(hybrid, singles[best], "success@5"),
    }


def _mean_mrr(rows: list[dict]) -> float:
    values = list(eval_v2.per_query_metric(rows, "mrr").values())
    return sum(values) / len(values) if values else 0.0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Retrieval ablation: mode x chunking x rerank")
    parser.add_argument("--queries", type=Path, required=True)
    parser.add_argument("--corpus", type=Path, default=Path("corpus"))
    parser.add_argument("--index-a", type=Path, default=Path("data/corpus.db"))
    parser.add_argument("--index-b", type=Path, default=Path("data/corpus_b.db"))
    parser.add_argument("--build-b", action="store_true", help="build index B (fixed windows) from the corpus first")
    parser.add_argument("--rerank", action="store_true", help="also run the LLM reranker (needs the live endpoint)")
    parser.add_argument("--out", type=Path, default=Path("data/eval/retrieval_ablation.json"))
    args = parser.parse_args(argv)
    encoder = default_encoder()
    if args.build_b:
        build_index(args.corpus, args.index_b, encoder, chunking="B")
    indexes = {"A": args.index_a, **({"B": args.index_b} if args.index_b.is_file() else {})}
    reranker = None
    if args.rerank:
        from rca.core.config import Settings
        from rca.llm.gateway import Gateway
        from rca.rag.rerank import LLMReranker

        reranker = LLMReranker(Gateway(Settings.from_env()))
    report = run_ablation(indexes, eval_v2.load_queries(args.queries), encoder=encoder, reranker=reranker)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
