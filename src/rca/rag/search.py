"""Read-only, incident-time-safe corpus retrieval.

    search_docs('stock-out on mobile', as_of='2026-10-01', db_path=Path('data/corpus.db'))
    search_docs(as_of='2026-10-01', fetch_id='rb-inventory', db_path=...)

Returns {status, message, version, results}; results are labelled untrusted document text.
Use mode='keyword', 'vector', or 'hybrid' to compare retrieval methods. Incident records
are hints, NOT proof about today's incident. Missing indexes/models return status='error'.
"""

import re
import sqlite3
from datetime import date, datetime
from pathlib import Path

import numpy as np

from rca.rag.embed import DIMENSIONS, BGEEncoder, RemoteEncoder, default_encoder
from rca.rag.index import estimate_tokens

WORDS = re.compile(r"\w+", re.UNICODE)
DEFAULT_BUDGET = 2000


def _as_date(value: date | datetime | str) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    return date.fromisoformat(str(value)).isoformat()


def _filters(document_type: str | None, cause: str | None, slice: str | None, exclude_id: str | None) -> tuple[str, list]:
    clauses = []
    parameters = []
    if document_type:
        clauses.append("d.type = ?")
        parameters.append(document_type)
    if cause:
        clauses.append("(EXISTS (SELECT 1 FROM json_each(d.causes) WHERE value = ?) OR json_extract(d.metadata, '$.cause') = ?)")
        parameters.extend((cause, cause))
    if slice:
        clauses.append(
            "(EXISTS (SELECT 1 FROM json_each(d.categories) WHERE value = ?) OR "
            "EXISTS (SELECT 1 FROM json_each(d.devices) WHERE value = ?) OR "
            "EXISTS (SELECT 1 FROM json_each(d.query_types) WHERE value = ?))"
        )
        parameters.extend([slice] * 3)
    if exclude_id:
        clauses.append("d.id != ?")
        parameters.append(exclude_id)
    return "".join(" AND " + clause for clause in clauses), parameters


def _visible(db: sqlite3.Connection, as_of: str, filters: str, params: list) -> list[sqlite3.Row]:
    return db.execute(
        "SELECT c.id chunk_id, c.doc_id, c.kind, c.text, d.date, d.type, d.title, d.summary, d.body "
        "FROM chunks c JOIN docs d ON d.id=c.doc_id WHERE d.date < ?" + filters + " ORDER BY c.id",
        [as_of, *params],
    ).fetchall()


def _rank_keyword(db: sqlite3.Connection, query: str, allowed: set[int]) -> list[int]:
    terms = list(dict.fromkeys(word.casefold() for word in WORDS.findall(query)))[:40]
    if not terms:
        return []
    expression = " OR ".join('"' + word + '"' for word in terms)
    # Rank over the filtered set: no future/filtered chunk gets into the top 20.
    matches = db.execute("SELECT rowid, bm25(chunks_fts) score FROM chunks_fts WHERE chunks_fts MATCH ?", (expression,))
    ranked = [(row[0], row[1]) for row in matches if row[0] in allowed]
    return [identifier for identifier, _ in sorted(ranked, key=lambda row: (row[1], row[0]))[:20]]


def _rank_vector(db: sqlite3.Connection, rows: list[sqlite3.Row], query: str, encoder: BGEEncoder | RemoteEncoder) -> list[int]:
    if not rows:
        return []
    vector = np.asarray(encoder.embed([query], query=True), dtype=np.float32)
    if vector.shape != (1, DIMENSIONS):
        raise ValueError("query embedding has wrong dimensions")
    blobs = dict(
        db.execute(
            "SELECT chunk_id, embedding FROM vectors WHERE chunk_id IN (" + ",".join("?" for _ in rows) + ")",
            [row["chunk_id"] for row in rows],
        )
    )
    if len(blobs) != len(rows):
        raise ValueError("index has missing vectors")
    matrix = np.stack([np.frombuffer(blobs[row["chunk_id"]], dtype=np.float32) for row in rows])
    if matrix.shape[1] != DIMENSIONS:
        raise ValueError("index vector has wrong dimensions")
    scores = matrix @ vector[0]
    indices = sorted(range(len(rows)), key=lambda i: (-scores[i], rows[i]["doc_id"], rows[i]["chunk_id"]))[:20]
    return [rows[index]["chunk_id"] for index in indices]


def _merge(lists: list[list[int]], rows: dict[int, sqlite3.Row]) -> list[int]:
    scores = {}
    for ranked in lists:
        for rank, identifier in enumerate(ranked, 1):
            scores[identifier] = scores.get(identifier, 0) + 1 / (60 + rank)
    return sorted(scores, key=lambda identifier: (-scores[identifier], rows[identifier]["doc_id"], identifier))


def _result(row: sqlite3.Row, rank: int, score: float, text: str) -> dict:
    return {
        "id": row["doc_id"],
        "chunk_id": row["chunk_id"],
        "rank": rank,
        "score": score,
        "date": row["date"],
        "type": row["type"],
        "title": row["title"],
        "text": text,
        "hint": row["type"] == "incident",
        "untrusted": True,
        "text_label": "untrusted document text",
        "estimated_tokens": estimate_tokens(text),
    }


def _fit(text: str, summary: str, remaining: int) -> str:
    if estimate_tokens(text) <= remaining:
        return text
    # Prefer the whole summary; otherwise cut at a sentence/section boundary, never exceed budget.
    candidate = summary if estimate_tokens(summary) < estimate_tokens(text) else text
    if estimate_tokens(candidate) <= remaining:
        return candidate
    paragraphs = re.split(r"(?<=[.!?])\s+|\n\n+", candidate)
    kept = []
    for part in paragraphs:
        trial = " ".join([*kept, part])
        if estimate_tokens(trial) > remaining:
            break
        kept.append(part)
    return " ".join(kept)


def search_docs(
    query: str | None = None,
    *,
    as_of: date | datetime | str,
    db_path: Path = Path("data/corpus.db"),
    document_type: str | None = None,
    cause: str | None = None,
    slice: str | None = None,
    fetch_id: str | None = None,
    exclude_id: str | None = None,
    mode: str = "hybrid",
    budget: int = DEFAULT_BUDGET,
    limit: int = 3,
    encoder: BGEEncoder | RemoteEncoder | None = None,
) -> dict:
    """Search dated documents, or fetch one ID; filter before ranking, enforce a shared text budget.

    `as_of` is exclusive (a document dated on the incident start is invisible).
    Cause and slice match frontmatter arrays exactly. `exclude_id` enables leave-one-out evaluation.
    `encoder` is injectable for offline tests; production constructs a verified local BGE encoder.
    """
    if mode not in {"keyword", "vector", "hybrid"} or budget < 0 or limit < 0:
        return {"status": "error", "message": "invalid retrieval options", "version": None, "results": []}
    try:
        cutoff = _as_date(as_of)
        db_path = Path(db_path)
        if not db_path.is_file():
            raise FileNotFoundError("corpus index is missing")
        # Model failure is not silently disguised as keyword-only search in hybrid mode.
        if fetch_id is None and mode != "keyword":
            encoder = encoder if encoder is not None else default_encoder()
        with sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True) as db:
            db.row_factory = sqlite3.Row
            version = db.execute("SELECT value FROM meta WHERE key='version'").fetchone()[0]
            filters, params = _filters(document_type, cause, slice, exclude_id)
            rows = _visible(db, cutoff, filters, params)
            if fetch_id:
                rows = [row for row in rows if row["doc_id"] == fetch_id]
                ranked = [rows[0]["chunk_id"]] if rows else []
            else:
                if not query or not query.strip():
                    return {"status": "no_data", "message": "no documents found", "version": version, "results": []}
                by_id = {row["chunk_id"]: row for row in rows}
                keyword = _rank_keyword(db, query, set(by_id)) if mode != "vector" else []
                vector = _rank_vector(db, rows, query, encoder) if mode != "keyword" else []
                ranked = _merge([keyword, vector], by_id)
            by_id = {row["chunk_id"]: row for row in rows}
            results = []
            remaining = budget
            seen = set()
            for identifier in ranked:
                row = by_id[identifier]
                if row["doc_id"] in seen:
                    continue
                seen.add(row["doc_id"])
                text = row["body"] if row["type"] == "incident" else row["text"]
                text = _fit(text, row["summary"], remaining)
                if not text:
                    continue
                score = sum(
                    1 / (60 + listed.index(identifier) + 1)
                    for listed in ([keyword, vector] if not fetch_id else [[identifier]])
                    if identifier in listed
                )
                results.append(_result(row, len(results) + 1, score, text))
                remaining -= estimate_tokens(text)
                if len(results) >= (1 if fetch_id else limit) or remaining == 0:
                    break
            return {
                "status": "ok" if results else "no_data",
                "message": "" if results else "no documents found",
                "version": version,
                "results": results,
            }
    except (OSError, ValueError, RuntimeError, sqlite3.Error, KeyError, IndexError) as error:
        return {"status": "error", "message": f"retrieval unavailable: {error}", "version": None, "results": []}
