"""AUTO blocks for the small-model compensation table and the README headline (T41)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from render_docs_core import COMMANDS, EFFECT_KEYS, Context, pending, table, ui_cell  # noqa: E402

from rca.harness import report as hreport  # noqa: E402
from rca.harness.metrics import LABEL  # noqa: E402
from rca.harness.schema import read_jsonl  # noqa: E402

# ---------------------------------------------------------------- compensation table, README


def pass_text(ctx: Context, system: str) -> str | None:
    run = ctx.best(system)
    return None if run is None else f"{hreport.interval(ctx.metrics(run)['pass_rate'])} ({run['split']}, n={len(run['rows'])})"


def ladder_effect(ctx: Context, a: str, b: str) -> str | None:
    data = ctx.ladder()
    if not data:
        return None
    found = {}
    for entry in data.get("strategies", []):
        for key in EFFECT_KEYS:
            if entry["name"].split()[0] in (a, b) and entry.get("metrics", {}).get(key):
                found[entry["name"].split()[0]] = ui_cell(entry["metrics"][key])
                break
    return f"{a}: {found[a]}; {b}: {found[b]}" if a in found and b in found else None


def count_class(ctx: Context, cls: str) -> str | None:
    path = ctx.data / "reports" / "eval" / "failures.jsonl"
    return str(sum(1 for r in read_jsonl(path) if r.get("class") == cls)) if path.is_file() else None


def llm_share(ctx: Context, test, label: str) -> str | None:
    rows = ctx.llm_rows()
    if not rows:
        return None
    return f"{sum(1 for r in rows if test(r))} of {len(rows)} calls {label}"


def metric_of(ctx: Context, system: str, key: str) -> str | None:
    run = ctx.best(system)
    return None if run is None else f"{hreport.interval(ctx.metrics(run)[key])} ({system}, {run['split']})"


def retrieval_effect(ctx: Context) -> str | None:
    data = ctx.json(ctx.data / "eval" / "retrieval_ablation.json")
    cells = (data or {}).get("cells", {})
    a, b = cells.get("hybrid/A/none"), cells.get("hybrid/A/rerank")
    if not a or not b:
        return None

    def pick(cell: dict) -> str:
        return hreport.interval(cell["cohorts"]["all_with_cause"]["metrics"]["mrr"])

    return f"MRR hybrid {pick(a)}; hybrid with reranker {pick(b)}"


def joined(*parts: str | None) -> str | None:
    """The parts joined with '; ', or None if any part is missing (a half-measured effect is not shown)."""
    return None if any(p is None for p in parts) else "; ".join(parts)


def effect_rows(ctx: Context) -> list[tuple]:
    """(id, mechanism, what is measured, value or None, artifact, command). A None value renders as pending."""
    metric, ui = ctx.ui_metric, ctx.ui_metric
    invalid = llm_share(ctx, lambda r: r["outcome"] == "invalid_output", "invalid")
    valid_cells = (metric("citation_validity", "valid_before_fill"), metric("citation_validity", "valid_after_fill"))
    rule_baseline, single_prompt = pass_text(ctx, "rules"), pass_text(ctx, "prompt")
    within = metric_of(ctx, "agent", "completion_within_budget")
    plant = ui("injection", "plant_success_rate")
    ladder, db, ev = "reports/eval/context_ladder.json", "investigator.db", "eval/runs"
    fails = "reports/eval/failures.jsonl"
    return [
        (
            "M1",
            "code fills numbers",
            "claims valid before / after code fills the placeholders",
            None if None in valid_cells else f"{ui_cell(valid_cells[0])} / {ui_cell(valid_cells[1])}",
            "reports/eval/citation_validity.json",
            COMMANDS["ui"],
        ),
        (
            "M2",
            "verdict engine",
            "pass rate of Rule-based baseline (0 model calls) and of Single-prompt baseline",
            joined(
                rule_baseline and f"Rule-based baseline {rule_baseline}",
                single_prompt and f"Single-prompt baseline {single_prompt}",
            ),
            f"{ev} (Rule-based baseline and Single-prompt baseline)",
            COMMANDS["dev"],
        ),
        (
            "M3",
            "attribution",
            "share error on compound incidents (rule-based baseline)",
            metric_of(ctx, "rules", "share_mae_compound"),
            f"{ev} (rule-based baseline)",
            COMMANDS["dev"],
        ),
        (
            "M4",
            "digest reducer",
            "ladder: C0 (raw output) against C1 (digests)",
            ladder_effect(ctx, "C0", "C1"),
            ladder,
            COMMANDS["ladder"],
        ),
        (
            "M5",
            "exact tokens and guard",
            "calls the guard had to change",
            llm_share(ctx, lambda r: bool(r["ladder"]), "were trimmed, shrunk or rejected"),
            db,
            COMMANDS["db"],
        ),
        (
            "M6",
            "guided JSON and repair",
            "model calls with invalid output; class F4 failures",
            joined(invalid, None if count_class(ctx, "F4") is None else f"F4: {count_class(ctx, 'F4')}"),
            f"{db} and {fails}",
            COMMANDS["db"],
        ),
        (
            "M7",
            "citation validator",
            "unsupported-claim failures (class F5)",
            count_class(ctx, "F5"),
            fails,
            COMMANDS["failures"],
        ),
        (
            "M8",
            "response cache",
            "calls served from the cache",
            llm_share(ctx, lambda r: bool(r["cache_hit"]), "were cache hits"),
            db,
            COMMANDS["db"],
        ),
        (
            "M9",
            "step and tool caps",
            "completion within budget (Full agent); class F6 failures",
            joined(within, None if count_class(ctx, "F6") is None else f"F6: {count_class(ctx, 'F6')}"),
            f"{ev} (Full agent)",
            COMMANDS["dev"],
        ),
        (
            "M10",
            "abstention",
            "abstention precision (Full agent)",
            metric_of(ctx, "agent", "abstention_precision"),
            f"{ev} (Full agent)",
            COMMANDS["dev"],
        ),
        (
            "M11",
            "critic",
            "ladder: C4 (no critic) against C5 (critic)",
            ladder_effect(ctx, "C4", "C5"),
            ladder,
            COMMANDS["ladder"],
        ),
        (
            "M12",
            "hybrid retrieval and reranker",
            "retrieval MRR without and with the reranker",
            retrieval_effect(ctx),
            "eval/retrieval_ablation.json",
            COMMANDS["retrieval"],
        ),
        (
            "M13",
            "untrusted-text quarantine",
            "paired injection runs where the verdict moved toward the plant",
            None if plant is None else ui_cell(plant),
            "reports/eval/injection.json",
            COMMANDS["ui"],
        ),
        (
            "M14",
            "stateless nodes and brief",
            "ladder: C1 against C2 (adds the brief)",
            ladder_effect(ctx, "C1", "C2"),
            ladder,
            COMMANDS["ladder"],
        ),
        (
            "M15",
            "thinking off, temperature 0, seed",
            "repeat runs with identical output",
            None if ui("determinism", "identical_rate") is None else ui_cell(ui("determinism", "identical_rate")),
            "reports/eval/determinism.json",
            COMMANDS["ui"],
        ),
        (
            "M16",
            "windows chosen by code",
            "no ablation is planned",
            "see `docs/review/streams/s2.md` for the scripted-incident evidence",
            "",
            "",
        ),
    ]


def small_model_effects(ctx: Context) -> str:
    rows = [
        [key, name, what, (value if value is not None else pending(art, cmd)).replace("\n", " ")]
        for key, name, what, value, art, cmd in effect_rows(ctx)
    ]
    return table(["#", "mechanism", "what is measured", "measured effect"], rows)


def readme_headline(ctx: Context) -> str:
    runs = [r for r in ctx.runs() if r["split"] == "heldout" and r["name"] == "heldout-run-1"] or [
        r for r in ctx.runs() if r["split"] == "dev"
    ]
    if not runs:
        return "Results pending: no evaluation run exists yet. " + pending("data/eval/runs/*/*/scored.jsonl", COMMANDS["dev"])
    split = runs[0]["split"]
    body = []
    for r in sorted(runs, key=lambda x: x["system"]):
        m = ctx.metrics(r)
        body.append(
            [
                r["system"],
                str(m["n_items"]),
                hreport.interval(m["pass_rate"]),
                hreport.interval(m["top1_recall_single"]),
                hreport.interval(m["abstention_recall"]),
            ]
        )
    note = "held-out set, first run" if split == "heldout" else "**dev set only; the held-out run has not happened**"
    return "\n\n".join(
        [
            f"Evaluation ({note}). Data label: {LABEL}.",
            table(["system", "items", "pass rate [95%]", "top-1 recall, single cause [95%]", "abstention recall [95%]"], body),
        ]
    )
