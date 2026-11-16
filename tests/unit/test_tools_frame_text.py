"""Read-only, retry, timeout, as-of and untrusted-text contracts for the investigation tools."""

import math
import sqlite3
import time
from datetime import timedelta

import pytest

from rca.tools import call_tool
from rca.tools.base import Result, ToolArgs, ToolSpec
from tools_fixture import AS_OF, TODAY, build, context


@pytest.fixture
def ctx(tmp_path):
    folder = build(tmp_path)
    found = context(folder)
    yield found
    found.telemetry.close()


def test_context_cannot_write_even_when_passed_a_writable_handle(ctx):
    with pytest.raises(sqlite3.OperationalError):
        ctx.telemetry.execute("CREATE TABLE forbidden (id INTEGER)")


def test_after_as_of_is_refused_and_a_bad_slice_is_a_structured_error(ctx):
    window = {"start": TODAY.isoformat(), "end": (AS_OF + timedelta(minutes=5)).isoformat()}
    assert "after the as-of time" in call_tool("kpi_timeseries", window, ctx).reason
    bad = call_tool("kpi_timeseries", {"slice": "not-a-slice", "start": TODAY.isoformat(), "end": AS_OF.isoformat()}, ctx)
    assert bad.status == "error" and "slice" in bad.reason


def test_a_failure_is_retried_once_but_not_more(ctx):
    attempts = []

    def broken(context, arguments):
        attempts.append(1)
        raise RuntimeError("temporary")

    registry = {"stub": ToolSpec("stub", ToolArgs, broken, ())}
    result = call_tool("stub", {}, ctx, registry)
    assert len(attempts) == 2 and result.status == "error" and "failed twice" in result.reason
    assert call_tool("kpi_timeseries", {"start": TODAY.isoformat(), "end": AS_OF.isoformat()}, ctx).status == "ok"


def test_timeout_retries_once_on_a_separate_connection(ctx):
    attempts = []
    connections = []
    ctx.timeout_seconds = 0.01

    def slow(context, arguments):
        attempts.append(1)
        connections.append(context.telemetry)
        time.sleep(0.1)
        return Result()

    result = call_tool("stub", {}, ctx, {"stub": ToolSpec("stub", ToolArgs, slow, ())})
    assert result.status == "error" and "TimeoutError" in result.reason and len(attempts) == 2
    assert connections[0] is not connections[1] and all(db is not ctx.telemetry for db in connections)


def test_non_finite_values_are_inconsistent_without_crashing(ctx):
    def broken(context, arguments):
        return Result(numbers={"bad": math.nan, "good": 7.0})

    result = call_tool("stub", {}, ctx, {"stub": ToolSpec("stub", ToolArgs, broken, ())})
    assert result.status == "inconsistent" and result.numbers == {"good": 7.0}


def test_search_docs_reports_unavailable_without_index(ctx):
    result = call_tool("search_docs", {"query": "ranker runbook"}, ctx)
    assert result.status == "error" and "corpus index is missing" in result.reason


def test_text_search_is_dated_bounded_and_untrusted(ctx):
    start = TODAY + timedelta(hours=12)
    end = TODAY + timedelta(hours=14)
    with sqlite3.connect(ctx.telemetry.execute("PRAGMA database_list").fetchone()[2]) as writer:
        writer.executemany(
            "INSERT INTO text_artifacts VALUES (?, ?, ?, ?, ?)",
            [
                (
                    "older",
                    (start + timedelta(minutes=3)).isoformat(),
                    "ticket",
                    "support",
                    "checkout delivery fee charged unexpectedly",
                ),
                ("later", (AS_OF + timedelta(hours=1)).isoformat(), "ticket", "support", "checkout delivery fee charged"),
            ],
        )
    args = {"query": "delivery fee checkout", "start": start.isoformat(), "end": end.isoformat()}
    result = call_tool("search_evidence_text", args, ctx)
    assert result.status == "ok" and result.data["mode"] == "keyword-only"
    assert [row["id"] for row in result.data["snippets"]] == ["older"]
    assert result.data["snippets"][0]["untrusted"] is True
    empty = call_tool("search_evidence_text", {**args, "query": "zirconium"}, ctx)
    assert empty.status == "no_data" and "no text evidence found" in empty.reason
