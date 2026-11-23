"""AUTO blocks for performance and cost (T41)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from render_docs_core import COMMANDS, LIMITS, Context, num, pending, table  # noqa: E402

from rca.rag.stats import percentile  # noqa: E402

# ---------------------------------------------------------------- performance


def calls_ok(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r["outcome"] == "ok" and not r["cache_hit"]]


def seconds(values: list[float], q: float) -> str:
    result = percentile([v / 1000 for v in values], q)
    return num(result, 2)


def latency(ctx: Context) -> str:
    rows, parts = ctx.llm_rows(), []
    if rows is None:
        parts.append(pending("data/investigator.db (table llm_calls)", COMMANDS["db"]))
    else:
        ok = calls_ok(rows)
        by_purpose = sorted({r["purpose"] for r in ok})
        body = [
            [
                p,
                str(len([r for r in ok if r["purpose"] == p])),
                seconds([r["wire_ms"] for r in ok if r["purpose"] == p], 50),
                seconds([r["wire_ms"] for r in ok if r["purpose"] == p], 90),
            ]
            for p in by_purpose
        ]
        body.append(["all", str(len(ok)), seconds([r["wire_ms"] for r in ok], 50), seconds([r["wire_ms"] for r in ok], 90)])
        parts.append(
            "Per call, wire time in seconds, successful calls that reached the endpoint (cache hits never count):\n\n"
            + table(["purpose", "calls", "p50", "p90"], body)
        )
        per = {}
        for r in rows:
            if not r["cache_hit"]:
                per[r["investigation_id"]] = per.get(r["investigation_id"], 0.0) + r["queue_ms"] + r["wire_ms"]
        values = list(per.values())
        parts.append(
            "Model time per investigation (queue plus wire, seconds): "
            f"{len(values)} investigations, p50 {seconds(values, 50)}, p90 {seconds(values, 90)}."
        )
    runs = ctx.runs()
    if runs:
        body = [
            [
                r["split"],
                f"{r['system']} ({r['name']})",
                str(len(r["rows"])),
                num(percentile([x["wall_seconds"] for x in r["rows"]], 50), 2),
                num(percentile([x["wall_seconds"] for x in r["rows"]], 90), 2),
            ]
            for r in runs
        ]
        parts.append(
            "Wall seconds per investigation, from the scored rows:\n\n"
            + table(["split", "system (run)", "items", "p50", "p90"], body)
        )
    else:
        parts.append(pending("data/eval/runs/*/*/scored.jsonl", COMMANDS["dev"]))
    return "\n\n".join(parts)


def per_item(rows: list[dict], key: str) -> list[float]:
    return [float(r[key]) for r in rows]


def tokens_calls(ctx: Context) -> str:
    runs = ctx.runs()
    if not runs:
        return pending("data/eval/runs/*/*/scored.jsonl", COMMANDS["dev"])
    body = []
    for r in runs:
        rows = r["rows"]
        tokens = [x["prompt_tokens"] + x["completion_tokens"] for x in rows]
        body.append(
            [
                r["split"],
                f"{r['system']} ({r['name']})",
                str(len(rows)),
                num(sum(per_item(rows, "steps")) / len(rows), 2),
                num(percentile(per_item(rows, "steps"), 90), 1),
                num(sum(per_item(rows, "tool_calls")) / len(rows), 2),
                num(percentile(per_item(rows, "tool_calls"), 90), 1),
                num(sum(tokens) / len(rows), 0),
                num(percentile(tokens, 90), 0),
            ]
        )
    head = ["split", "system (run)", "items", "LLM calls mean", "p90", "tool calls mean", "p90", "tokens per item mean", "p90"]
    return table(head, body)


def throughput(ctx: Context) -> str:
    limits = table(["published limit", "value"], [[k, v] for k, v in LIMITS])
    rows = ctx.llm_rows()
    if rows is None:
        return limits + "\n\n" + pending("data/investigator.db (table llm_calls)", COMMANDS["db"])
    ok = calls_ok(rows)
    mean_wire = sum(r["wire_ms"] for r in ok) / len(ok) / 1000 if ok else None
    ceiling = None if not mean_wire else min(60.0, 60.0 / mean_wire)
    peak = max((r["prompt_tokens"] + (r["max_tokens"] or 0) for r in rows if r["prompt_tokens"] is not None), default=None)
    outcomes: dict[str, int] = {}
    for r in rows:
        outcomes[r["outcome"]] = outcomes.get(r["outcome"], 0) + 1
    measured = [
        ["calls recorded", str(len(rows))],
        ["mean wire seconds per successful call", num(mean_wire, 2)],
        ["serial ceiling, calls per minute (one active request, capped at 60)", num(ceiling, 1)],
        ["largest prompt tokens + `max_tokens` over all calls (limit 8,192)", "n/a" if peak is None else str(peak)],
        ["calls changed by the pre-flight guard (ladder not empty)", str(sum(1 for r in rows if r["ladder"]))],
        ["outcomes", ", ".join(f"{k}: {v}" for k, v in sorted(outcomes.items()))],
    ]
    return limits + "\n\n" + table(["measured from llm_calls", "value"], measured)


def cache(ctx: Context) -> str:
    rows = ctx.llm_rows()
    if rows is None:
        return pending("data/investigator.db (table llm_calls)", COMMANDS["db"])
    purposes = sorted({r["purpose"] for r in rows})
    body = []
    for p in [*purposes, None]:
        group = [r for r in rows if p is None or r["purpose"] == p]
        hits = sum(1 for r in group if r["cache_hit"])
        body.append([p or "all", str(len(group)), str(hits), num(hits / len(group), 3) if group else "n/a"])
    return table(["purpose", "calls", "cache hits", "hit rate"], body)


# ---------------------------------------------------------------- cost


def prices(ctx: Context):
    return ctx.json(ctx.root / "docs" / "report" / "cost_assumptions.json")


def cost_per_run(ctx: Context) -> str:
    parts, runs = [], ctx.runs()
    if runs:
        body = []
        for r in runs:
            rows = r["rows"]
            body.append(
                [
                    r["split"],
                    f"{r['system']} ({r['name']})",
                    str(len(rows)),
                    str(int(sum(per_item(rows, "steps")))),
                    str(int(sum(per_item(rows, "tool_calls")))),
                    str(sum(x["prompt_tokens"] for x in rows)),
                    str(sum(x["completion_tokens"] for x in rows)),
                    num(sum(per_item(rows, "wall_seconds")) / 3600, 3),
                    num(sum(x["prompt_tokens"] + x["completion_tokens"] for x in rows) / len(rows), 0),
                ]
            )
        head = [
            "split",
            "system (run)",
            "items",
            "LLM calls",
            "tool calls",
            "prompt tokens",
            "completion tokens",
            "wall hours",
            "tokens per investigation",
        ]
        parts.append(table(head, body))
    else:
        parts.append(pending("data/eval/runs/*/*/scored.jsonl", COMMANDS["dev"]))
    rows = ctx.llm_rows()
    if rows is None:
        parts.append(pending("data/investigator.db (table llm_calls)", COMMANDS["db"]))
    else:
        reached = [r for r in rows if not r["cache_hit"]]
        hours = sum(r["wire_ms"] for r in reached) / 3.6e6
        parts.append(
            f"Exclusive key-hours (sum of wire time of the {len(reached)} calls that reached the endpoint, "
            f"out of {len(rows)} recorded): {num(hours, 3)}."
        )
    return "\n\n".join(parts)


def notional_cost(ctx: Context) -> str:
    assumed = prices(ctx)
    if assumed is None:
        return pending("docs/report/cost_assumptions.json", "create it (see docs/COST_ANALYSIS.md, section 3)")
    table_rows = [
        ["price per million input tokens", f"{assumed['input_per_million_tokens']:.2f} {assumed['currency']}"],
        ["price per million output tokens", f"{assumed['output_per_million_tokens']:.2f} {assumed['currency']}"],
    ]
    out = [f"**{assumed['label']}**", table(["assumption (edit `docs/report/cost_assumptions.json`)", "value"], table_rows)]
    runs = ctx.runs()
    if not runs:
        return "\n\n".join([*out, pending("data/eval/runs/*/*/scored.jsonl", COMMANDS["dev"])])
    body = []
    for r in runs:
        rows = r["rows"]
        total = (
            sum(x["prompt_tokens"] for x in rows) * assumed["input_per_million_tokens"]
            + sum(x["completion_tokens"] for x in rows) * assumed["output_per_million_tokens"]
        ) / 1e6
        body.append([r["split"], f"{r['system']} ({r['name']})", f"{total:.4f}", f"{total / len(rows):.5f}"])
    head = ["split", "system (run)", f"notional {assumed['currency']} for the run", "per investigation"]
    return "\n\n".join([*out, table(head, body)])
