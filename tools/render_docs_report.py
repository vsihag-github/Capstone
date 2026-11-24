"""AUTO blocks that the 12-page report needs: the four-system table, the pre-declared claims H1 to H3, retrieval per mode.

Each block reads only run artifacts and says ``pending: <file and command>`` when its artifact is missing. No number is typed.
The four system ids are the harness ids: rules, prompt, agent-no-rag, agent.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from render_docs_core import COMMANDS, Context, pending, table  # noqa: E402

from rca.harness import report as hreport  # noqa: E402
from rca.harness.metrics import LABEL, compare_systems  # noqa: E402

SYSTEMS = (  # harness id, the name used in the report
    ("rules", "Rule-based baseline"),
    ("prompt", "Single-prompt baseline"),
    ("agent-no-rag", "Agent without retrieval"),
    ("agent", "Full agent"),
)
CLAIMS = (  # as hreport.comparison_section declares them: tag, better system, other system, metric, statement
    ("H1", "agent", "prompt", "top1", "Full agent beats Single-prompt baseline on top-1 recall"),
    ("H1", "agent", "rules", "top1", "Full agent beats Rule-based baseline on top-1 recall"),
    ("H2", "agent", "agent-no-rag", "passed", "retrieval helps (Full agent beats Agent without retrieval)"),
    ("H3", "agent", "prompt", "outcome_correct", "Full agent abstains better than Single-prompt baseline (items with no cause)"),
)
RETRIEVAL_FILES = (  # label, candidate locations (see Context.artifact), shape
    ("hosted embeddings, frozen generated queries", ("repo:docs/review/results/retrieval_v2_hosted.json",), "modes"),
    ("local embeddings, frozen generated queries", ("eval/retrieval_v2.json",), "modes"),
    ("ablation cells (mode / chunking / reranker)", ("eval/retrieval_ablation.json",), "cells"),
)
RETRIEVAL_COMMAND = (
    "uv run python -m rca.harness.gold --index data/corpus.db --out docs/review/results/retrieval_v2_hosted.json "
    "(RCA_EMBEDDER=auto), or " + COMMANDS["retrieval"]
)
METRIC_KEYS = ("pass_rate", "outcome_accuracy", "top1_recall_single", "top3_recall_compound", "share_mae_compound")


def run_rows(ctx: Context, split: str, system: str) -> list[dict] | None:
    """The scored rows of the run used for claims on ``split``: the first held-out run, or the dev run."""
    name = "heldout-run-1" if split == "heldout" else "dev"
    for run in ctx.runs():
        if run["split"] == split and run["system"] == system and run["name"] == name:
            return run["rows"]
    return None


def calibration_cell(metrics: dict) -> str:
    parts = [
        f"{level} {hreport.fmt(c['accuracy']['point'], 2)} (n={c['n']})" for level, c in metrics["calibration"].items() if c["n"]
    ]
    return "; ".join(parts) if parts else "no answers"


def systems_table(ctx: Context) -> str:
    """One row per system, from its claim run (first held-out run, else dev): every headline metric with its 95% interval."""
    if not ctx.runs():
        return pending("data/eval/runs/*/*/scored.jsonl", COMMANDS["dev"])
    header = [
        "system (run)",
        "n",
        "pass rate",
        "outcome acc.",
        "top-1 (single)",
        "top-3 (compound)",
        "share MAE",
        "abstention precision",
        "abstention recall",
        "high-conf. wrong",
        "calibration (accuracy by confidence)",
        "tool calls",
        "tokens per item",
        "seconds",
    ]
    rows, missing = [], []
    for system, name in SYSTEMS:
        run = ctx.best(system)
        if run is None:
            missing.append(system)
            continue
        m = ctx.metrics(run)
        rows.append(
            [
                f"{name} ({run['split']}, {run['name']})",
                str(m["n_items"]),
                *(hreport.interval(m[k]) for k in METRIC_KEYS[:5]),
                hreport.interval(m["abstention_precision"]),
                hreport.interval(m["abstention_recall"]),
                hreport.interval(m["high_confidence_wrong_rate"]),
                calibration_cell(m),
                hreport.interval(m["tool_calls_mean"]),
                hreport.interval(m["tokens_per_item_mean"]),
                hreport.interval(m["wall_seconds_mean"]),
            ]
        )
    parts = [f"Data label: {LABEL}. Intervals are 95% bootstrap intervals over items.", table(header, rows)]
    parts += [
        pending(f"data/eval/runs/<split>/{s}/scored.jsonl", COMMANDS["dev"].replace("--system rules", f"--system {s}"))
        for s in missing
    ]
    return "\n\n".join(parts)


def hypotheses(ctx: Context) -> str:
    """H1 to H3 with the rule's verdict: supported only if the lower bound of the paired difference is above zero."""
    if not ctx.runs():
        return pending("data/eval/runs/heldout/<system>/heldout-run-1/scored.jsonl", COMMANDS["heldout"])
    rows, missing = [], []
    for tag, first, second, metric, text in CLAIMS:
        for split in ("heldout", "dev"):
            a, b = run_rows(ctx, split, first), run_rows(ctx, split, second)
            if a is not None and b is not None:
                break
        else:
            missing.append((tag, first, second))
            rows.append([tag, text, "not run", "", "", "pending"])
            continue
        if tag == "H3":
            a, b = [r for r in a if r["should_abstain"]], [r for r in b if r["should_abstain"]]
        result = compare_systems(a, b, metric=metric)
        d = result["difference"]
        if d["point"] is None:
            verdict = "no paired items"
        else:
            low = hreport.fmt(d["low"])
            verdict = (
                f"supported: lower bound {low} is above 0" if d["low"] > 0 else f"not supported: lower bound {low} is not above 0"
            )
        if split == "dev":
            verdict += " (dev run, exploratory: the declared test is the held-out run)"
        rows.append([tag, text, str(result["n_pairs"]), hreport.interval(d), hreport.fmt(result["mcnemar"]["p_value"]), verdict])
    parts = [
        "A claim is supported only if the lower bound of the 95% paired-bootstrap interval of the difference is above 0; an "
        "interval "
        "that includes 0 is reported as not supported. McNemar p is exact and two-sided.",
        table(["claim", "statement", "pairs", "difference [95% interval]", "McNemar p", "verdict"], rows),
    ]
    needed = sorted(
        {s for _, a, b in missing for s in (a, b) if run_rows(ctx, "heldout", s) is None and run_rows(ctx, "dev", s) is None}
    )
    parts += [
        pending(f"data/eval/runs/heldout/{s}/heldout-run-1/scored.jsonl", COMMANDS["heldout"].replace("<SYS>", s)) for s in needed
    ]
    return "\n\n".join(parts)


def retrieval_cells(data: dict, shape: str) -> list[tuple[str, dict]]:
    """(name, pooled cohort) for every mode or cell that has queries with a cause."""
    items = (
        [(mode, v["all_generated"]["cohorts"].get("all_with_cause")) for mode, v in sorted(data.get("modes", {}).items())]
        if shape == "modes"
        else [(name, cell["cohorts"].get("all_with_cause")) for name, cell in sorted(data.get("cells", {}).items())]
    )
    return [(name, pooled) for name, pooled in items if pooled]


def retrieval_sources(ctx: Context) -> list[tuple[str, dict, str, list[tuple[str, dict]]]]:
    """(label, data, shape, cells) for each retrieval artifact that exists and has rows, hosted results first."""
    found = []
    for label, candidates, shape in RETRIEVAL_FILES:
        data = ctx.artifact(*candidates)
        cells = retrieval_cells(data, shape) if data else []
        if cells:
            found.append((label, data, shape, cells))
    return found


def _retrieval_rows(cells: list[tuple[str, dict]]) -> list[list[str]]:
    keys = ("precision@5", "recall@5", "success@5", "mrr")
    return [
        [name, str(pooled["n"])]
        + [f"{hreport.interval(pooled['metrics'][k])} (chance {hreport.fmt(pooled['metrics'][k]['chance'])})" for k in keys]
        for name, pooled in cells
    ]


def retrieval_modes(ctx: Context) -> str:
    """Precision, recall, success and MRR at 5 per retrieval mode, each beside its chance baseline."""
    parts = []
    for label, data, shape, cells in retrieval_sources(ctx):
        head = ["mode" if shape == "modes" else "cell", "queries", "precision@5", "recall@5", "success@5", "MRR"]
        parts += [f"{label} ({data.get('data_label', LABEL)}):", table(head, _retrieval_rows(cells))]
    return "\n\n".join(parts) if parts else pending("docs/review/results/retrieval_v2_hosted.json", RETRIEVAL_COMMAND)
