"""Dated hybrid corpus retrieval and separate keyword search over published, untrusted text artifacts."""

import re
import sqlite3
from datetime import datetime

from pydantic import Field, model_validator

from rca.core.constants import LIMITS, TOOL_LIMITS
from rca.tools.base import Result, Status, ToolArgs, ToolContext, WindowArgs, clean_text, tool
from rca.tools.changes import parse_ts

MAX_QUERY_CHARS = 120  # also bounds the queries the remediation step builds


class DocsArgs(ToolArgs):
    query: str | None = Field(default=None, max_length=MAX_QUERY_CHARS)
    document_type: str | None = None
    cause: str | None = None
    slice: str | None = None
    fetch_id: str | None = None

    @model_validator(mode="after")
    def needs_query_or_id(self):
        if not self.fetch_id and not self.query:
            raise ValueError("provide a query or fetch_id")
        return self


@tool("search_docs", DocsArgs)
def search_docs(ctx: ToolContext, args: DocsArgs) -> Result:
    """Only pre-incident corpus documents; historical records are hints, not evidence for this incident."""
    if ctx.corpus_path is None:
        return Result.without(Status.ERROR, "retrieval unavailable: corpus index is missing")
    from rca.rag.search import search_docs as retrieve

    cutoff = min(time for time in (ctx.incident.onset, ctx.incident.started, ctx.as_of) if time is not None)
    found = retrieve(
        query=args.query,
        as_of=cutoff,
        db_path=ctx.corpus_path,
        document_type=args.document_type,
        cause=args.cause,
        slice=args.slice,
        fetch_id=args.fetch_id,
    )
    status = Status(found["status"])
    if status is not Status.OK:
        return Result.without(status, found["message"], data={"version": found["version"], "documents": []})
    documents = found["results"]
    return Result(
        status,
        "",
        f"Found {len(documents)} dated reference document(s); past incidents are hints, not current evidence",
        data={"version": found["version"], "documents": documents},
    )


class TextArgs(WindowArgs):
    query: str = Field(min_length=1, max_length=TOOL_LIMITS.text_query_chars)
    kinds: list[str] | None = None


_WORDS = re.compile(r"[\w]+", re.UNICODE)


def _tokens(text: str) -> list[str]:
    return [word.casefold() for word in _WORDS.findall(text) if len(word) > 2]


@tool("search_evidence_text", TextArgs, provides=("artifact_kind", "minutes_before_onset", "quote"))
def search_evidence_text(ctx: ToolContext, args: TextArgs) -> Result:
    start, end = ctx.window(args.start, args.end)
    allowed = set(ctx.spec.artifacts.sources)
    if args.kinds is not None and set(args.kinds) - allowed:
        unknown = sorted(set(args.kinds) - allowed)
        return Result.without(Status.ERROR, f"unknown artifact kind: {', '.join(unknown)}", (start, end))
    terms = _tokens(args.query)
    if not terms:
        return Result.without(Status.NO_DATA, "no text evidence found: the query has no searchable words", (start, end))
    # FTS5 lives in memory: the evidence database remains read-only. Porter stemming handles ordinary inflections.
    with sqlite3.connect(":memory:") as index:
        index.execute("CREATE VIRTUAL TABLE snippets USING fts5(id UNINDEXED, text, tokenize='porter unicode61')")
        rows = ctx.telemetry.execute(
            "SELECT id, ts, kind, text FROM text_artifacts WHERE ts >= ? AND ts <= ? ORDER BY ts, id",
            (start.isoformat(), min(end, ctx.as_of).isoformat()),
        ).fetchall()
        visible = {}
        for identifier, timestamp, kind, text in rows:
            moment = parse_ts(timestamp)
            if moment < start or moment > min(end, ctx.as_of) or (args.kinds is not None and kind not in args.kinds):
                continue
            visible[identifier] = (moment, kind, text)
            index.execute("INSERT INTO snippets(id, text) VALUES (?, ?)", (identifier, text))
        if not visible:
            return Result.without(
                Status.NO_DATA, "no text evidence found", (start, end), data={"mode": "keyword-only", "snippets": []}
            )
        query = " OR ".join(f'"{term}"' for term in terms)
        ranked = index.execute(
            "SELECT id, bm25(snippets) FROM snippets WHERE snippets MATCH ? ORDER BY bm25(snippets), id",
            (query,),
        ).fetchall()
    snippets = []
    for identifier, score in ranked:
        moment, kind, text = visible[identifier]
        overlap = len(set(terms) & set(_tokens(text))) / len(set(terms))
        if overlap < ctx.spec.thresholds.tools.text_min_term_share:
            continue
        if len(snippets) >= TOOL_LIMITS.text_snippets:
            break
        snippets.append(
            {
                "id": identifier,
                "kind": kind,
                "time": moment.isoformat(timespec="seconds"),
                "text": clean_text(text, TOOL_LIMITS.text_snippet_chars),
                "untrusted": True,
                "score": score,
                "support_eligible": (
                    ctx.incident.onset is not None
                    and abs((ctx.incident.onset - moment).total_seconds()) <= LIMITS.text_window_minutes * 60
                ),
            }
        )
    if not snippets:
        return Result.without(
            Status.NO_DATA, "no text evidence found", (start, end), data={"mode": "keyword-only", "snippets": []}
        )
    closest = snippets[0]
    numbers = {}
    if ctx.incident.onset:
        numbers["minutes_before_onset"] = (ctx.incident.onset - datetime.fromisoformat(closest["time"])).total_seconds() / 60
    data = {"mode": "keyword-only", "snippets": snippets}
    return Result(
        Status.OK,
        "",
        f"Found {len(snippets)} published text snippet(s) (keyword-only; semantic search arrives in step 6)",
        numbers,
        data,
        (start, end),
    )
