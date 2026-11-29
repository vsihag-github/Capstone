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
from rca.rag.embedtext import incident_embedding_text
from rca.setup_model import MODEL_SHA256, REVISION

# Bump when the text we embed changes: the corpus version must change even if no document byte did.
CHUNKING = "incident-text-slice-free-v1"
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


def _summary_section(body: str) -> str:
    match = SUMMARY.search(body)
    return match.group(1).strip() if match else body.split("\n\n", 1)[0].strip()


def incident_summary(metadata: dict, body: str) -> str:
    """What the agent is shown for an incident: title, Summary and metadata words, slice included."""
    fields = ("causes", "categories", "devices", "query_types")
    words = " ".join(str(word) for key in fields for word in metadata.get(key, []))
    return f"{metadata['title']}\n{_summary_section(body)}\n{words}".strip()


def document_chunks(metadata: dict, body: str, vocabulary: frozenset[str] | None = None) -> list[tuple[str, str]]:
    """Incidents embed a slice-free summary; reference notes index each Markdown section.

    The slice stays in the document's metadata (and in what search shows), but not in the text that is embedded or
    keyword-indexed, so a query about one device is not drawn to incidents that merely happened on that device.
    """
    if metadata["type"] == "incident":
        return [("summary", incident_embedding_text(metadata, _summary_section(body), vocabulary))]
    headings = list(SECTION.finditer(body))
    if not headings:
        return [("section", body)]
    return [("section", body[heading.start() : headings[index + 1].start() if index + 1 < len(headings) else len(body)].strip())
            for index, heading in enumerate(headings)]


NOT_DOCUMENTS = {"TEMPLATE.md", "PROVENANCE.md", "REVIEW.md"}


def _opens_with_front_matter(path: Path) -> bool:
    with path.open(encoding="utf-8") as handle:
        return handle.read(3) == "+++"


def document_paths(corpus_dir: Path) -> list[Path]:
    """The corpus documents: Markdown files that open with TOML front matter.

    Guidelines, review sheets and other notes kept beside the corpus do not, so they are never indexed. A file that
    does open with front matter but is malformed is still passed on, and fails loudly in ``parse_document``.
    """
    return sorted(path for path in Path(corpus_dir).rglob("*.md") if path.name not in NOT_DOCUMENTS and _opens_with_front_matter(path))


def corpus_version(paths: list[Path], root: Path) -> str:
    """Stable across machines, directory traversal orders and build times."""
    digest = hashlib.sha256()
    for value in (REVISION, MODEL_SHA256, CHUNKING):
        digest.update(value.encode())
        digest.update(b"\0")
    for path in sorted(paths, key=lambda item: item.relative_to(root).as_posix()):
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def build_index(corpus_dir: Path, db_path: Path, encoder: BGEEncoder | RemoteEncoder | None = None) -> str:
    """Build a new SQLite FTS5 + 384-float index; return stable corpus version id.

    An optional encoder with `embed(texts)` is useful in offline tests. The production default
    verifies the pinned model; no model is downloaded. An invalid build never replaces an existing index.
    """
    corpus_dir, db_path = Path(corpus_dir), Path(db_path)
    paths = document_paths(corpus_dir)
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
                chunks = document_chunks(metadata, body)
                summary = incident_summary(metadata, body) if metadata["type"] == "incident" else body.split("\n\n", 1)[0]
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
                if vectors.shape != (len(texts), DIMENSIONS) or not np.isfinite(vectors).all():
                    raise ValueError("encoder returned invalid 384-dimensional vectors")
                db.executemany("INSERT INTO vectors VALUES (?, ?)",
                               [(identifier, vector.tobytes()) for (identifier, _), vector in zip(texts, vectors, strict=True)])
                cut = [texts[position][0] for position in getattr(encoder, "truncated", [])]
                if cut:
                    owners = sorted({row[0] for row in db.execute(
                        f"SELECT doc_id FROM chunks WHERE rowid IN ({','.join('?' * len(cut))})", cut)})
                    logging.getLogger(__name__).warning("chunks cut to the embedding token limit in: %s", ", ".join(owners))
            db.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('rebuild')")
            db.executemany("INSERT INTO meta VALUES (?, ?)",
                           [("version", version), ("document_count", str(len(documents))), ("chunk_count", str(len(texts))),
                            ("embedder", getattr(encoder, "name", "custom"))])
        temporary.replace(db_path)
    finally:
        temporary.unlink(missing_ok=True)
    return version
