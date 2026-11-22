"""Offline leave-one-out retrieval evaluation. Run with ``python -m rca.rag.evaluate``.

Only source-labelled handwritten incident files in the handwritten directory count.
Authorship must be verified by the corpus owner; source labels alone cannot prove it.
Missing or undersized cohorts are unavailable, never padded with scripted documents.
"""

import argparse
import json
import random
import sqlite3
from pathlib import Path

from rca.rag.embed import BGEEncoder, RemoteEncoder, default_encoder
from rca.rag.index import corpus_version, parse_document
from rca.rag.queries import similar_incident_query
from rca.rag.search import search_docs

MODES = ("keyword", "vector", "hybrid")
SOURCES = ("scripted", "handwritten")


def _records(corpus_dir: Path) -> dict[str, list[dict]]:
    records: dict[str, list[dict]] = {source: [] for source in SOURCES}
    identifiers: set[str] = set()
    for source in SOURCES:
        folder = corpus_dir / ("records/scripted" if source == "scripted" else "handwritten")
        for path in sorted(folder.rglob("*.md")) if folder.is_dir() else ():
            if path.name in {"TEMPLATE.md", "PROVENANCE.md", "REVIEW.md"}:
                continue
            metadata, _ = parse_document(path)
            if metadata["type"] != "incident" or metadata["source"] != source:
                raise ValueError(f"{path}: evaluation cohort requires an {source} incident with matching source")
            if metadata["id"] in identifiers:
                raise ValueError(f"duplicate evaluation document id: {metadata['id']}")
            identifiers.add(metadata["id"])
            records[source].append(metadata)
    return records


def _query(record: dict) -> str:
    # No body, title, suspected cause, or answer enters the query.
    facts = record.get("facts", {})
    footprint = {key: str(facts[key]) for key in ("stage", "change_percent") if key in facts} if isinstance(facts, dict) else {}
    return similar_incident_query(
        categories=record.get("categories", ()),
        devices=record.get("devices", ()),
        query_types=record.get("query_types", ()),
        footprint=footprint,
        time=record["date"],
    )


def evaluate(
    index_path: Path,
    corpus_dir: Path,
    *,
    sample_size: int = 50,
    seed: int = 42,
    encoder: BGEEncoder | RemoteEncoder | None = None,
    report_path: Path | None = None,
) -> dict:
    """Evaluate 50 sampled scripted and 50 source-labelled handwritten incidents.

    A hit requires a *different*, older incident sharing at least one cause. The
    as-of cutoff is exclusive. The index must contain each sampled record, and
    is verified against the supplied corpus before scoring.
    An incomplete cohort has no numeric rates, even if some records are present.
    """
    if sample_size < 1:
        raise ValueError("sample_size must be positive")
    index_path, corpus_dir = Path(index_path), Path(corpus_dir)
    records = _records(corpus_dir)
    if not index_path.is_file():
        raise FileNotFoundError(f"corpus index is missing: {index_path}")
    with sqlite3.connect(f"file:{index_path.resolve()}?mode=ro", uri=True) as db:
        version_row = db.execute("SELECT value FROM meta WHERE key='version'").fetchone()
        if version_row is None:
            raise ValueError("index has no corpus version")
        version = version_row[0]
        indexed = {row[0]: row[1] for row in db.execute("SELECT id, date FROM docs")}
    paths = sorted(path for path in corpus_dir.rglob("*.md") if path.name not in {"TEMPLATE.md", "PROVENANCE.md", "REVIEW.md"})
    if version != corpus_version(paths, corpus_dir):
        raise ValueError("index version does not match the supplied corpus")
    indexed_causes = {record["id"]: set(record.get("causes", ())) for cohort in records.values() for record in cohort}
    # Reject mismatched or stale indexes rather than print deceptively precise numbers.
    for source in SOURCES:
        for record in records[source]:
            if indexed.get(record["id"]) != record["date"]:
                raise ValueError(f"index missing or dated differently: {record['id']}")
    chosen = {
        source: random.Random(f"{seed}:{source}").sample(records[source], sample_size)
        if len(records[source]) >= sample_size
        else []
        for source in SOURCES
    }
    report = {
        "corpus_version": version,
        "sample_size": sample_size,
        "seed": seed,
        "handwritten_authorship": "source-labelled; independently verify team authorship before citing scores",
        "sources": {},
    }
    if any(chosen.values()):
        encoder = encoder if encoder is not None else default_encoder()
    for source in SOURCES:
        if not chosen[source]:
            report["sources"][source] = {
                "status": "unavailable",
                "available_records": len(records[source]),
                "required_records": sample_size,
                "reason": f"only {len(records[source])} source-labelled {source} incident records; need {sample_size}",
                "modes": {mode: {"hit_at_3": None, "hit_at_5": None} for mode in MODES},
            }
            continue
        counts = {mode: {3: 0, 5: 0} for mode in MODES}
        for record in chosen[source]:
            causes = set(record.get("causes", ())) - {"none"}
            for mode in MODES:
                result = search_docs(
                    _query(record),
                    as_of=record["date"],
                    db_path=index_path,
                    document_type="incident",
                    exclude_id=record["id"],
                    mode=mode,
                    limit=5,
                    budget=2000,
                    encoder=encoder,
                )
                if result["status"] == "error":
                    raise RuntimeError(f"{source}/{record['id']}/{mode}: {result['message']}")
                hits = []
                for item in result["results"]:
                    if item["id"] == record["id"] or item["date"] >= record["date"]:
                        raise ValueError(f"retrieval leaked own or future record: {item['id']}")
                    # Read cause labels from the dated evaluation corpus, not retrieved prose.
                    hits.append(item["id"])
                for k in (3, 5):
                    if any(causes & indexed_causes.get(identifier, set()) for identifier in hits[:k]):
                        counts[mode][k] += 1
        report["sources"][source] = {
            "status": "ok",
            "available_records": len(records[source]),
            "evaluated": sample_size,
            "modes": {
                mode: {
                    "hit_at_3": counts[mode][3] / sample_size,
                    "hit_at_5": counts[mode][5] / sample_size,
                    "hits_at_3": counts[mode][3],
                    "hits_at_5": counts[mode][5],
                }
                for mode in MODES
            },
        }
    if report_path is not None:
        output = Path(report_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate dated, leave-one-out corpus retrieval")
    parser.add_argument("--index", type=Path, default=Path("data/corpus.db"))
    parser.add_argument("--corpus", type=Path, default=Path("corpus"))
    parser.add_argument("--report", type=Path, default=Path("data/reports/retrieval-eval.json"))
    args = parser.parse_args()
    print(json.dumps(evaluate(args.index, args.corpus, report_path=args.report), indent=2))


if __name__ == "__main__":
    main()
