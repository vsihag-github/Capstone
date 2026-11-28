"""The report renderer: every results table is regenerated from the JSONL and JSON artifacts, so no number is typed by hand.

``rca eval-report`` reads the run folders under ``--runs-dir`` (``dev/<system>/`` and ``heldout/<system>/heldout-run-N/``),
recomputes the metrics from ``scored.jsonl`` (``metrics.json`` is only checked against the recomputation), and renders Markdown.
Optional artifacts in ``--eval-dir`` are rendered when present: ``retrieval_ablation.json`` and ``judge_agreement.json``; each run
folder may hold ``taxonomy.json``. The output has no clock time, so the same artifacts always give the same text. Synthetic data.
"""

import json
from pathlib import Path

from rca.harness.metrics import LABEL, compare_systems, compute_metrics
from rca.harness.schema import ABSTAIN_FAMILIES, SINGLE_FAMILIES, read_jsonl


def fmt(value, digits: int = 3) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def interval(entry: dict | None) -> str:
    """``0.667 [0.500, 0.833]`` for an interval dict; ``n/a`` when the metric has no items."""
    if not entry or entry.get("point") is None:
        return "n/a"
    return f"{fmt(entry['point'])} [{fmt(entry['low'])}, {fmt(entry['high'])}]"


def table(header: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    return "\n".join(lines + ["| " + " | ".join(row) + " |" for row in rows])


def find_runs(runs_dir: Path) -> list[dict]:
    """Every run folder with scored rows: {split, system, name, path, rows}. Held-out re-runs are separate runs."""
    runs = []
    for scored in sorted(Path(runs_dir).glob("*/*/scored.jsonl")) + sorted(Path(runs_dir).glob("heldout/*/*/scored.jsonl")):
        path = scored.parent
        split = "dev" if path.parent.parent.name == "dev" or path.parent.name == "dev" else "heldout"
        system = path.name if split == "dev" else path.parent.name
        runs.append(
            {
                "split": split,
                "system": system,
                "name": "dev" if split == "dev" else path.name,
                "path": path,
                "rows": read_jsonl(scored),
            }
        )
    unique = {run["path"]: run for run in runs}
    return sorted(unique.values(), key=lambda r: (r["split"], r["system"], r["name"]))


def stale_metrics(run: dict) -> bool:
    """True when metrics.json exists and differs from the recomputation (someone edited a file, or the scorer changed)."""
    stored = Path(run["path"]) / "metrics.json"
    return stored.is_file() and json.loads(stored.read_text(encoding="utf-8")) != json.loads(
        json.dumps(compute_metrics(run["rows"]))
    )


def _label(run: dict) -> str:
    return f"{run['system']} ({run['name']})"


def results_section(runs: list[dict], metrics: dict[Path, dict]) -> str:
    header = [
        "split",
        "system (run)",
        "n",
        "pass rate",
        "outcome acc.",
        "top-1 recall (single)",
        "top-3 recall (compound)",
        "share MAE (compound)",
        "abstention precision",
        "abstention recall",
        "high-conf. wrong",
        "within budget",
    ]
    rows = []
    for run in runs:
        m = metrics[run["path"]]
        rows.append(
            [
                run["split"],
                _label(run),
                str(m["n_items"]),
                *(
                    interval(m[k])
                    for k in (
                        "pass_rate",
                        "outcome_accuracy",
                        "top1_recall_single",
                        "top3_recall_compound",
                        "share_mae_compound",
                        "abstention_precision",
                        "abstention_recall",
                        "high_confidence_wrong_rate",
                        "completion_within_budget",
                    )
                ),
            ]
        )
    cost = [
        [
            run["split"],
            _label(run),
            interval(metrics[run["path"]]["tool_calls_mean"]),
            fmt(metrics[run["path"]]["tool_calls_p90"], 1),
            interval(metrics[run["path"]]["tokens_per_item_mean"]),
            interval(metrics[run["path"]]["wall_seconds_mean"]),
            str(metrics[run["path"]]["n_errored"]),
        ]
        for run in runs
    ]
    note = "Intervals are 95% paired-bootstrap percentile intervals over items (10,000 resamples, fixed seed)."
    return "\n\n".join(
        [
            "## Results by system",
            note,
            table(header, rows),
            "### Cost and reliability",
            table(
                [
                    "split",
                    "system (run)",
                    "tool calls (mean)",
                    "tool calls (p90)",
                    "tokens per item",
                    "wall seconds",
                    "errored items",
                ],
                cost,
            ),
        ]
    )


def family_section(runs: list[dict], metrics: dict[Path, dict]) -> str:
    families = (*SINGLE_FAMILIES, "compound", *ABSTAIN_FAMILIES)
    rows = [
        [
            run["split"],
            _label(run),
            *(
                (lambda f: f"{interval(f['pass_rate'])} (n={f['n']})" if f else "n/a")(
                    metrics[run["path"]]["by_family"].get(family)
                )
                for family in families
            ),
        ]
        for run in runs
    ]
    return "\n\n".join(["## Pass rate by family", table(["split", "system (run)", *families], rows)])


def calibration_section(runs: list[dict], metrics: dict[Path, dict]) -> str:
    rows = [
        [run["split"], _label(run), level, str(c["n"]), interval(c["accuracy"])]
        for run in runs
        for level, c in metrics[run["path"]]["calibration"].items()
    ]
    return "\n\n".join(
        ["## Accuracy by confidence level", table(["split", "system (run)", "confidence", "answers", "accuracy"], rows)]
    )


def _rows_of(runs: list[dict], split: str, system: str) -> list[dict] | None:
    candidates = [run for run in runs if run["split"] == split and run["system"] == system]
    return candidates[0]["rows"] if candidates else None  # the first run of a split; a re-run is shown beside it, not compared


def comparison_section(runs: list[dict]) -> str:
    """The pre-declared claims H1-H3 and every pair of systems on the same split; a claim needs the lower bound above 0."""
    claims = [
        ("H1", "agent", "prompt", "top1", "Full agent beats Single-prompt baseline on top-1 recall"),
        ("H1", "agent", "rules", "top1", "Full agent beats Rule-based baseline on top-1 recall"),
        ("H2", "agent", "agent-no-rag", "passed", "retrieval helps (Full agent beats Agent without retrieval)"),
        ("H3", "agent", "prompt", "outcome_correct", "Full agent abstains better than Single-prompt baseline (cause-less items)"),
    ]
    rows = []
    for tag, first, second, metric, text in claims:
        a, b = _rows_of(runs, "heldout", first), _rows_of(runs, "heldout", second)
        if a is None or b is None:
            rows.append([tag, text, "held-out run missing", "", "", "not run"])
            continue
        if tag == "H3":
            a, b = [r for r in a if r["should_abstain"]], [r for r in b if r["should_abstain"]]
        result = compare_systems(a, b, metric=metric)
        d = result["difference"]
        verdict = "n/a" if d["point"] is None else "supported" if d["low"] > 0 else "not supported"
        rows.append([tag, text, str(result["n_pairs"]), interval(d), fmt(result["mcnemar"]["p_value"]), verdict])
    text = [
        "## Pre-declared claims (held-out, first run)",
        "A claim is supported only if the lower bound of the paired difference is above 0; an interval that includes 0 is "
        "reported as not supported. The McNemar p-value is exact and two-sided.",
        table(["claim", "statement", "pairs", "difference [95% interval]", "McNemar p", "verdict"], rows),
    ]
    pairs = []
    for split in ("dev", "heldout"):
        systems = sorted({run["system"] for run in runs if run["split"] == split})
        for i, first in enumerate(systems):
            for second in systems[i + 1 :]:
                result = compare_systems(_rows_of(runs, split, first), _rows_of(runs, split, second))
                pairs.append(
                    [
                        split,
                        f"{first} - {second}",
                        str(result["n_pairs"]),
                        interval(result["difference"]),
                        fmt(result["mcnemar"]["p_value"]),
                    ]
                )
    if pairs:
        text += [
            "### All pairs, pass rate (exploratory)",
            table(["split", "pair", "items", "difference [95% interval]", "McNemar p"], pairs),
        ]
    return "\n\n".join(text)


def retrieval_section(path: Path) -> str | None:
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for name, cell in sorted(data["cells"].items()):
        pooled = cell["cohorts"].get("all_with_cause")
        if not pooled:
            continue
        m = pooled["metrics"]
        rows.append(
            [
                name,
                str(pooled["n"]),
                *(f"{interval(m[k])} (chance {fmt(m[k]['chance'])})" for k in ("mrr", "success@5", "precision@5", "recall@5")),
            ]
        )
    out = [
        "## Retrieval ablation (synthetic corpus and queries)",
        data["data_label"],
        table(["cell (mode/chunking/rerank)", "queries", "MRR", "success@5", "precision@5", "recall@5"], rows),
    ]
    primary = data.get("primary")
    if primary:
        mrr = primary["mrr"]
        out += [
            "### Primary comparison (declared in advance)",
            f"{primary['hybrid']} versus {primary['better_single']} on MRR: difference {interval(mrr['difference'])}, "
            f"claim: {mrr.get('claim', 'n/a')}; success@5 McNemar p = {fmt(primary['success@5']['mcnemar']['p_value'])}.",
        ]
    cause_less = {n: c.get("cause_less", {}).get("n", 0) for n, c in data["cells"].items()}
    if any(cause_less.values()):
        out.append(
            f"Queries without a cause are reported apart and are not counted as misses ({max(cause_less.values())} per cell)."
        )
    return "\n\n".join(out)


def judge_section(path: Path) -> str | None:
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for item, entry in data["judge_vs_human"].items():
        ceiling = data.get("human_vs_human", {}).get(item, {}).get("kappa")
        rows.append(
            [item, str(entry["n"]), fmt(entry["raw_agreement"]), interval(entry["kappa"]), interval(ceiling), entry["decision"]]
        )
    return "\n\n".join(
        [
            "## Judge agreement with humans",
            data["data_label"],
            f"An item is usable as a judged number only if judge-human kappa is at least {fmt(data['gate_kappa'], 1)}.",
            table(["rubric item", "n", "raw agreement", "judge-human kappa", "human-human kappa", "decision"], rows),
        ]
    )

CLASS_COLUMNS = ("F1", "F2", "F2c", "F3", "F4", "F5", "F6", "F7", "unclassified")


def taxonomy_section(runs: list[dict]) -> str | None:
    rows = []
    for run in runs:
        path = Path(run["path"]) / "taxonomy.json"
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            rows.append(
                [
                    run["split"],
                    _label(run),
                    str(data["n_failures"]),
                    *(str(data["primary_counts"].get(k, 0)) for k in CLASS_COLUMNS),
                ]
            )
    if not rows:
        return None
    header = ["split", "system (run)", "failures", "F1", "F2", "F2c", "F3", "F4", "F5", "F6", "F7", "unclassified"]
    return "\n\n".join(["## Failure taxonomy (code pre-labels; a human confirms)", table(header, rows)])


def render(runs_dir: Path, eval_dir: Path | None = None) -> str:
    """The whole report as Markdown. Every number comes from the artifacts; nothing is typed."""
    eval_dir = Path(eval_dir) if eval_dir else Path(runs_dir).parent
    runs = find_runs(Path(runs_dir))
    metrics = {run["path"]: compute_metrics(run["rows"]) for run in runs}
    parts = ["# Evaluation results", f"**Data label:** {LABEL}. Targets are targets; every number below was measured by code."]
    if not runs:
        parts.append("No run folders with scored rows were found; nothing to report yet.")
    else:
        inventory = [
            [run["split"], run["system"], run["name"], str(len(run["rows"])), "yes" if stale_metrics(run) else "no"]
            for run in runs
        ]
        parts += ["## Runs", table(["split", "system", "run", "items", "metrics.json differs from recomputation"], inventory)]
        repeats = sorted({run["system"] for run in runs if run["split"] == "heldout" and run["name"] != "heldout-run-1"})
        if repeats:
            parts.append(
                "**Held-out re-run:** " + ", ".join(repeats) + " has more than one held-out run; "
                "every run is listed above and the first is the one used for the claims."
            )
        parts += [
            results_section(runs, metrics),
            family_section(runs, metrics),
            calibration_section(runs, metrics),
            comparison_section(runs),
        ]
        parts.append(taxonomy_section(runs) or "")
    parts += [
        retrieval_section(eval_dir / "retrieval_ablation.json") or "",
        judge_section(eval_dir / "judge_agreement.json") or "",
    ]
    return "\n\n".join(part for part in parts if part) + "\n"


def main(args) -> int:
    text = render(Path(args.runs_dir), Path(args.eval_dir))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out}")
    return 0
