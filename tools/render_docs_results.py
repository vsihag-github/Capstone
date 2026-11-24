"""AUTO blocks for the dataset and the evaluation results (T41)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from render_docs_core import COMMANDS, Context, demote, pending, table, ui_cell  # noqa: E402

from rca.harness import freeze
from rca.harness import report as hreport  # noqa: E402
from rca.harness.metrics import LABEL  # noqa: E402
from rca.harness.schema import read_jsonl  # noqa: E402
from rca.safety import render as safety_render  # noqa: E402

# ---------------------------------------------------------------- dataset


def dataset_manifest(ctx: Context) -> str:
    path = ctx.root / "eval" / "MANIFEST.json"
    manifest = ctx.json(path)
    if manifest is None:
        return pending("eval/MANIFEST.json", "uv run python -m rca.harness.freeze --truth-dir <truth folder>")
    files = manifest["files"]
    try:  # the freeze module's own convention is the authority for the root hash
        matches = freeze.verify(ctx.root / "eval") == manifest["root_hash"]
    except (freeze.FreezeError, OSError, KeyError):
        matches = False
    rows = [[f"`{name}`", str(manifest["counts"].get(name, "n/a")), f"`{files[name][:16]}`"] for name in sorted(files)]
    return "\n\n".join(
        [
            table(["file", "rows", "sha256 (first 16 hex)"], rows),
            f"Root hash: `{manifest['root_hash']}`. Recomputed from the files in `eval/`: "
            + ("**matches**." if matches else "**does not match, or a file is missing**."),
            f"The manifest names the tag `{manifest.get('tag', 'n/a')}`; whether that git tag exists is checked with "
            "`git tag -l eval-frozen-v1`, not by this renderer. Synthetic data: "
            + ("yes." if manifest.get("synthetic") else "not stated."),
        ]
    )


# ---------------------------------------------------------------- results


def run_inventory(ctx: Context) -> str:
    runs = ctx.runs()
    if not runs:
        return pending("data/eval/runs/*/*/scored.jsonl", COMMANDS["dev"])
    rows = [[r["split"], r["system"], r["name"], str(len(r["rows"])), "yes" if hreport.stale_metrics(r) else "no"] for r in runs]
    return table(["split", "system", "run", "items", "metrics.json differs from recomputation"], rows)


def final_results(ctx: Context) -> str:
    runs = ctx.runs()
    if not runs:
        return pending("data/eval/runs/*/*/scored.jsonl", COMMANDS["dev"])
    metrics = {r["path"]: ctx.metrics(r) for r in runs}
    parts = [
        f"Data label: {LABEL}.",
        hreport.results_section(runs, metrics),
        hreport.family_section(runs, metrics),
        hreport.calibration_section(runs, metrics),
    ]
    return demote("\n\n".join(parts))


def final_comparisons(ctx: Context) -> str:
    runs = ctx.runs()
    if not runs:
        return pending("data/eval/runs/*/*/scored.jsonl", COMMANDS["dev"])
    return demote(hreport.comparison_section(runs))


def failure_taxonomy(ctx: Context) -> str:
    """Counts per failure class for every run that has a taxonomy.json; the columns are the classes present in the files."""
    found = []
    for run in ctx.runs():
        data = ctx.json(Path(run["path"]) / "taxonomy.json")
        if data:
            found.append((run, data))
    if not found:
        return pending("<run folder>/taxonomy.json", "the taxonomy pass of the run (rca.harness.taxonomy)")
    classes = sorted({c for _, d in found for c in d["primary_counts"] if c != "unclassified"})
    rows = [
        [
            run["split"],
            f"{run['system']} ({run['name']})",
            str(d["n_failures"]),
            *(str(d["primary_counts"].get(c, 0)) for c in classes),
        ]
        + [str(d["primary_counts"].get("unclassified", 0))]
        for run, d in found
    ]
    heading = "Failure taxonomy (code pre-labels; a human confirms)"
    return table(["split", "system (run)", "failures", *classes, "unclassified"], rows) + f"\n\n{heading}."


ROLLUP = (  # docs/report/OUTLINE.md R3: the four classes the template names, and the F-classes that roll up into each
    ("retrieval miss", ("F7", "F2c")),
    ("reasoning error", ("F2", "F3")),
    ("tool-call error", ("F1", "F4", "F6")),
    ("hallucination", ("F5",)),
)


def failure_rollup(ctx: Context) -> str:
    rows = []
    for run in ctx.runs():
        data = ctx.json(Path(run["path"]) / "taxonomy.json")
        if not data:
            continue
        counts = data["primary_counts"]
        cells = []
        for _, classes in ROLLUP:
            present = [c for c in classes if c in counts]
            cell = str(sum(counts[c] for c in present))
            cells.append(
                cell + (f" (no {'/'.join(c for c in classes if c not in counts)} in file)" if len(present) < len(classes) else "")
            )
        rows.append(
            [
                run["split"],
                f"{run['system']} ({run['name']})",
                str(data["n_failures"]),
                *cells,
                str(counts.get("unclassified", 0)),
            ]
        )
    if not rows:
        return pending("<run folder>/taxonomy.json", "the taxonomy pass of the run (rca.harness.taxonomy)")
    head = ["split", "system (run)", "failures", *[f"{n} ({'+'.join(c)})" for n, c in ROLLUP], "unclassified"]
    return table(head, rows)


def retrieval_layer(ctx: Context) -> str:
    text = hreport.retrieval_section(ctx.data / "eval" / "retrieval_ablation.json")
    return demote(text) if text else pending("data/eval/retrieval_ablation.json", COMMANDS["retrieval"])


def ui_table(ctx: Context, names: tuple[str, ...]) -> str:
    rows, missing = [], []
    for name in names:
        data = ctx.ui(name)
        if data is None:
            missing.append(name)
            continue
        for metric, entry in sorted(data.get("metrics", {}).items()):
            target = entry.get("target")
            rows.append(
                [
                    name,
                    str(data.get("system", "")),
                    str(data.get("split", "")),
                    metric,
                    ui_cell(entry),
                    "n/a" if target is None else str(target),
                ]
            )
    parts = [table(["artifact", "system", "split", "metric", "value [95% interval], n", "target [T]"], rows)] if rows else []
    parts += [pending(f"data/reports/eval/{n}.json", COMMANDS["ui"]) for n in missing]
    return "\n\n".join(parts)


def reasoning_layer(ctx: Context) -> str:
    judge = hreport.judge_section(ctx.data / "eval" / "judge_agreement.json")
    return "\n\n".join(
        [
            demote(judge) if judge else pending("data/eval/judge_agreement.json", COMMANDS["judge"]),
            ui_table(ctx, ("citation_validity", "planner", "labeler")),
        ]
    )


def ladder_block(ctx: Context) -> str:
    data = ctx.ladder()
    return (
        safety_render.prompting_table_markdown(data).strip()
        if data
        else pending("data/reports/eval/context_ladder.json", COMMANDS["ladder"])
    )


def followups_refusals(ctx: Context) -> str:
    return ui_table(ctx, ("followups", "refusals"))


def guardrails(ctx: Context) -> str:
    data = ctx.artifact("reports/eval/guardrails.json", "repo:docs/review/results/guardrails.json")
    offline = (
        "Offline code layer (fixtures written by the authors of the rules; not generalisation):\n\n"
        + safety_render.guardrails_markdown(data).strip()
        if data
        else pending("data/reports/eval/guardrails.json", COMMANDS["guardrails"])
    )
    return offline + "\n\nLive paired runs through the model:\n\n" + ui_table(ctx, ("injection", "pii"))


def human_review(ctx: Context) -> str:
    return ui_table(ctx, ("human_review",))


def failure_log(ctx: Context) -> str:
    path = ctx.data / "reports" / "eval" / "failures.jsonl"
    if not path.is_file():
        return pending("data/reports/eval/failures.jsonl", COMMANDS["failures"])
    return safety_render.failure_log_markdown(read_jsonl(path)).strip()


def prompting_table(ctx: Context) -> str:
    data = ctx.json(ctx.data / "reports" / "eval" / "prompting.json")
    return (
        safety_render.prompting_table_markdown(data).strip()
        if data
        else pending("data/reports/eval/prompting.json", COMMANDS["prompting"])
    )
