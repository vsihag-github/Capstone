"""Offline corpus indexing: `build_index(Path('corpus'), Path('data/corpus.db'), encoder)`.

Markdown uses TOML `+++` front matter. A build replaces the SQLite database; investigation-time
code only opens it read-only. Corpus version hashes relative paths, original bytes and model revision/hash.
"""

import hashlib
import json
import logging
import re
import sqlite3
import tomllib
from datetime import date, datetime
from pathlib import Path

import numpy as np

from rca.rag.embed import DIMENSIONS, BGEEncoder, RemoteEncoder, default_encoder
from rca.setup_model import MODEL_SHA256, REVISION

SECTION = re.compile(r"^#{1,3}\s+(.+?)\s*$", re.MULTILINE)
SUMMARY = re.compile(r"^#{1,3}\s+Summary\s*$\n(.*?)(?=^#{1,3}\s+|\Z)", re.MULTILINE | re.DOTALL | re.IGNORECASE)
SCHEMA = """
CREATE TABLE docs (id TEXT PRIMARY KEY, type TEXT NOT NULL, source TEXT NOT NULL, date TEXT NOT NULL,
    causes TEXT NOT NULL, categories TEXT NOT NULL, devices TEXT NOT NULL, query_types TEXT NOT NULL,
    severity TEXT, outcome TEXT, title TEXT NOT NULL, summary TEXT NOT NULL, body TEXT NOT NULL,
    estimated_tokens INTEGER NOT NULL, metadata TEXT NOT NULL);
CREATE TABLE chunks (id INTEGER PRIMARY KEY, doc_id TEXT NOT NULL REFERENCES docs(id), kind TEXT NOT NULL, text TEXT NOT NULL);
CREATE VIRTUAL TABLE chunks_fts USING fts5(text, content='chunks', content_rowid='id', tokenize='porter unicode61');
CREATE TABLE vectors (chunk_id INTEGER PRIMARY KEY REFERENCES chunks(id), embedding BLOB NOT NULL);
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE INDEX docs_date ON docs(date);
CREATE INDEX chunks_doc ON chunks(doc_id);
"""


def estimate_tokens(text: str) -> int:
    """Conservative common estimator, used for indexing and retrieval budgets."""
    return (len(text) * 5 + 15) // 16  # ceil(chars / 3.2)


def parse_document(path: Path) -> tuple[dict, str]:
    """Parse TOML front matter and Markdown body; reject missing core metadata."""
    raw = path.read_text(encoding="utf-8")
    match = re.match(r"\A\+\+\+\s*\n(.*?)\n\+\+\+\s*\n(.*)\Z", raw, re.DOTALL)
    if not match:
        raise ValueError(f"{path}: expected TOML +++ front matter")
    metadata = tomllib.loads(match.group(1))
    for key in ("id", "type", "title", "date", "source"):
        if not metadata.get(key):
            raise ValueError(f"{path}: missing {key}")
    if metadata["type"] not in {"incident", "runbook", "architecture", "config"}:
        raise ValueError(f"{path}: unknown document type")
    day = metadata["date"]
    if isinstance(day, datetime):
        day = day.date()
    metadata["date"] = date.fromisoformat(str(day)).isoformat()
    return metadata, match.group(2).strip()


CHUNKINGS = ("A", "B")
WINDOW_TOKENS, OVERLAP_TOKENS = 128, 32


def fixed_windows(text: str, window: int = WINDOW_TOKENS, overlap: int = OVERLAP_TOKENS) -> list[str]:
    """Fixed windows of about `window` tokens (by the `estimate_tokens` estimator) that share `overlap` tokens.

    Windows break on whitespace; the last window is never a tiny tail already covered by the one before it.
    """
    words = text.split()
    if not words:
        return []
    size, shared = int(window * 3.2), int(overlap * 3.2)  # characters; estimate_tokens is ceil(chars / 3.2)
    windows, start = [], 0
    while start < len(words):
        end, length = start, 0
        while end < len(words) and (length + len(words[end]) + (end > start) <= size or end == start):
            length += len(words[end]) + (end > start)
            end += 1
        windows.append(" ".join(words[start:end]))
        if end >= len(words):
            break
        back, kept = end, 0
        while back > start + 1 and kept + len(words[back - 1]) + 1 <= shared:
            back -= 1
            kept += len(words[back]) + 1
        start = max(back, start + 1)
    return windows


def document_chunks(metadata: dict, body: str, chunking: str = "A") -> list[tuple[str, str]]:
    """Strategy A (default): one summary chunk per incident, one chunk per reference section.

    Strategy B: fixed windows of about 128 tokens with overlap over the title and the whole body (every document type).
    """
    if chunking not in CHUNKINGS:
        raise ValueError(f"unknown chunking {chunking!r}; use one of {CHUNKINGS}")
    if chunking == "B":
        return [("window", text) for text in fixed_windows(f"{metadata['title']}\n{body}")]
    if metadata["type"] == "incident":
        match = SUMMARY.search(body)
        summary = match.group(1).strip() if match else body.split("\n\n", 1)[0].strip()
        fields = ("causes", "categories", "devices", "query_types")
        words = " ".join(str(word) for key in fields for word in metadata.get(key, []))
        return [("summary", f"{metadata['title']}\n{summary}\n{words}".strip())]
    headings = list(SECTION.finditer(body))
    if not headings:
        return [("section", body)]
    return [("section", body[heading.start() : headings[index + 1].start() if index + 1 < len(headings) else len(body)].strip())
            for index, heading in enumerate(headings)]


def corpus_version(paths: list[Path], root: Path) -> str:
    """Stable across machines, directory traversal orders and build times."""
    digest = hashlib.sha256()
    for value in (REVISION, MODEL_SHA256):
        digest.update(value.encode())
        digest.update(b"\0")
    for path in sorted(paths, key=lambda item: item.relative_to(root).as_posix()):
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def build_index(
    corpus_dir: Path, db_path: Path, encoder: BGEEncoder | RemoteEncoder | None = None, *, chunking: str = "A"
) -> str:
    """Build a new SQLite FTS5 + 384-float index; return stable corpus version id.

    An optional encoder with `embed(texts)` is useful in offline tests. The production default
    verifies the pinned model; no model is downloaded. An invalid build never replaces an existing index.
    `chunking` is "A" (summary or section chunks) or "B" (fixed windows with overlap); the choice is stored in the index meta.
    """
    if chunking not in CHUNKINGS:
        raise ValueError(f"unknown chunking {chunking!r}; use one of {CHUNKINGS}")
    corpus_dir, db_path = Path(corpus_dir), Path(db_path)
    paths = sorted(path for path in corpus_dir.rglob("*.md")
                   if path.name not in {"TEMPLATE.md", "PROVENANCE.md", "REVIEW.md"})
    documents = [parse_document(path) for path in paths]
    version = corpus_version(paths, corpus_dir)
    encoder = encoder if encoder is not None else default_encoder()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = db_path.with_name(db_path.name + ".building")
    temporary.unlink(missing_ok=True)
    try:
        with sqlite3.connect(temporary) as db:
            db.executescript(SCHEMA)
            texts = []
            for metadata, body in documents:
                chunks = document_chunks(metadata, body, chunking)
                summary_chunks = chunks if chunking == "A" else document_chunks(metadata, body)
                summary = summary_chunks[0][1] if metadata["type"] == "incident" else body.split("\n\n", 1)[0]
                values = [json.dumps(metadata.get(key, [])) for key in ("causes", "categories", "devices", "query_types")]
                db.execute("INSERT INTO docs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                           (metadata["id"], metadata["type"], metadata["source"], metadata["date"], *values,
                            metadata.get("severity"), metadata.get("outcome"), metadata["title"], summary, body,
                            estimate_tokens(body), json.dumps(metadata, sort_keys=True)))
                for kind, text in chunks:
                    cursor = db.execute("INSERT INTO chunks(doc_id, kind, text) VALUES (?, ?, ?)", (metadata["id"], kind, text))
                    texts.append((cursor.lastrowid, text))
            if texts:
                vectors = np.asarray(encoder.embed([text for _, text in texts]), dtype=np.float32)
                cut = [texts[position][0] for position in getattr(encoder, "truncated", [])]
                if cut:
                    owners = sorted({row[0] for row in db.execute(
                        f"SELECT doc_id FROM chunks WHERE rowid IN ({','.join('?' * len(cut))})", cut)})
                    logging.getLogger(__name__).warning("chunks cut to the embedding token limit in: %s", ", ".join(owners))
                if vectors.shape != (len(texts), DIMENSIONS) or not np.isfinite(vectors).all():
                    raise ValueError("encoder returned invalid 384-dimensional vectors")
                db.executemany("INSERT INTO vectors VALUES (?, ?)",
                               [(identifier, vector.tobytes()) for (identifier, _), vector in zip(texts, vectors, strict=True)])
            db.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('rebuild')")
            db.executemany("INSERT INTO meta VALUES (?, ?)",
                           [("version", version), ("document_count", str(len(documents))), ("chunk_count", str(len(texts))),
                            ("embedder", getattr(encoder, "name", "custom")), ("chunking", chunking)])
        temporary.replace(db_path)
    finally:
        temporary.unlink(missing_ok=True)
    return version
