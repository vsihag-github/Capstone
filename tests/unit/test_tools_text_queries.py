"""Five keyword phrasings of the same complaint, marked keyword-only until the embedding half arrives in step 6."""

import sqlite3
from datetime import timedelta

from rca.tools import call_tool
from tools_fixture import FAULT_START, build, context


def test_five_wordings_find_the_same_published_artifact(tmp_path):
    folder = build(tmp_path)
    with sqlite3.connect(folder / "telemetry.db") as writer:
        writer.execute(
            "INSERT INTO text_artifacts VALUES (?, ?, ?, ?, ?)",
            (
                "art-1",
                FAULT_START.isoformat(),
                "gateway_log",
                "payment gateway",
                "Primary payment route authorization fails: upstream timeout, gateway error, checkout order not completed",
            ),
        )
    ctx = context(folder)
    window = {"start": FAULT_START.isoformat(), "end": (FAULT_START + timedelta(hours=1)).isoformat()}
    questions = (
        "payment authorization failed",
        "gateway timeout checkout",
        "primary route error",
        "checkout order not completed",
        "payment gateway upstream timeout",
    )
    for question in questions:
        result = call_tool("search_evidence_text", {**window, "query": question}, ctx)
        assert result.status == "ok", (question, result.reason)
        assert result.data["mode"] == "keyword-only"
        assert result.data["snippets"][0]["id"] == "art-1"
    ctx.telemetry.close()
