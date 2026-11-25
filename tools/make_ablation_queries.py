#!/usr/bin/env python3
"""Write the retrieval queries the ablation may use: the dev-anchored generated queries, with their relevance sets.

    uv run python tools/make_ablation_queries.py [--index data/corpus.db] [--out data/eval/retrieval_queries_dev.jsonl]

The reranker and chunking ablation chooses settings, so the scoring policy (rule 9) forbids held-out-anchored queries in it: only
queries whose incident is in the dev split are written. Queries without a cause (no relevance set) are left out. Run it on the
machine that has the frozen gold set; it prints counts only, never query text.
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def select(queries: list) -> list:
    """Dev-anchored queries that have a relevance set."""
    return [q for q in queries if q.anchor_split == "dev" and not q.cause_less and q.relevant_ids]


def main(argv: list[str] | None = None) -> int:
    from rca.harness import gold

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--eval-dir", type=Path, default=ROOT / "eval")
    parser.add_argument("--index", type=Path, default=ROOT / "data" / "corpus.db")
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "eval" / "retrieval_queries_dev.jsonl")
    args = parser.parse_args(argv)
    queries = gold.retrieval_queries(args.eval_dir, args.index)
    chosen = select(queries)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("".join(q.model_dump_json() + "\n" for q in chosen), encoding="utf-8")
    print(f"wrote {args.out}: {len(chosen)} dev-anchored queries of {len(queries)} generated (held-out anchored are report-only)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
