#!/usr/bin/env python3
"""Regenerate the AUTO blocks of the documentation from run artifacts, so no result number is typed by hand (T41).

    uv run python tools/render_docs.py            # rewrite every block that changed
    uv run python tools/render_docs.py --check    # change nothing; exit 1 if any block is stale (for CI)

A block is ``<!-- AUTO:name -->`` ... ``<!-- AUTO:end -->``. Everything between the markers is replaced; text outside is
never touched. Rendering is deterministic (no clock, sorted inputs). A missing artifact renders as
``pending: <artifact and the command that makes it>`` and never as a number. Tables come from `rca.harness.report` and
`rca.safety.render` where they already exist.

Artifacts read (all under ``--data``, default ``data/``):
    eval/runs/dev/<system>/ and eval/runs/heldout/<system>/heldout-run-N/   scored.jsonl, taxonomy.json   (rca eval-run)
    eval/retrieval_ablation.json, eval/judge_agreement.json                   (rca.rag.ablation, rca.harness.judge)
    reports/eval/*.json   {system, split, n_items, synthetic, metrics{name: {value, ci_low, ci_high, n, target}}}
        followups, refusals, injection, pii, human_review, citation_validity, determinism, planner, labeler
    reports/eval/{failures.jsonl, prompting.json, context_ladder.json, guardrails.json}   (rca.safety.render formats)
    docs/review/results/*.json   committed aggregates (retrieval_v2_hosted.json); read when the data/ copy is absent
    investigator.db   the llm_calls table (rca.llm.gateway.CallLog)
and, from the repository: eval/MANIFEST.json, docs/report/cost_assumptions.json.

Code layout: render_docs_core (reader), render_docs_report (blocks of the 12-page report),
render_docs_results, render_docs_perf, render_docs_effects (one function per block).
"""

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import render_docs_effects as effects  # noqa: E402
import render_docs_perf as perf  # noqa: E402
import render_docs_report as report  # noqa: E402
import render_docs_results as results  # noqa: E402
from render_docs_core import ROOT, Context  # noqa: E402

BLOCK = re.compile(r"<!-- AUTO:(?P<name>[a-z0-9_]+) -->\n.*?<!-- AUTO:end -->", re.S)
TARGETS = (
    "README.md",
    "docs/EVALUATION_DATASET.md",
    "docs/EVALUATION_RESULTS.md",
    "docs/PERFORMANCE.md",
    "docs/COST_ANALYSIS.md",
    "docs/SMALL_MODEL.md",
    "docs/report/REPORT.md",
)
REGISTRY = {
    "dataset_manifest": results.dataset_manifest,
    "run_inventory": results.run_inventory,
    "final_results": results.final_results,
    "final_comparisons": results.final_comparisons,
    "systems_table": report.systems_table,
    "hypotheses": report.hypotheses,
    "retrieval_modes": report.retrieval_modes,
    "failure_taxonomy": results.failure_taxonomy,
    "failure_rollup": results.failure_rollup,
    "retrieval_layer": results.retrieval_layer,
    "reasoning_layer": results.reasoning_layer,
    "context_ladder": results.ladder_block,
    "followups_refusals": results.followups_refusals,
    "guardrails": results.guardrails,
    "human_review": results.human_review,
    "failure_log": results.failure_log,
    "prompting_table": results.prompting_table,
    "latency": perf.latency,
    "tokens_calls": perf.tokens_calls,
    "throughput": perf.throughput,
    "cache": perf.cache,
    "cost_per_run": perf.cost_per_run,
    "notional_cost": perf.notional_cost,
    "small_model_effects": effects.small_model_effects,
    "readme_headline": effects.readme_headline,
}


def render_text(text: str, ctx: Context, warn=None) -> str:
    """Replace every known AUTO block in ``text``; an unknown name is left alone and reported through ``warn``."""

    def replace(match: re.Match) -> str:
        name = match.group("name")
        if name not in REGISTRY:
            if warn:
                warn(f"unknown AUTO block '{name}' left untouched")
            return match.group(0)
        return f"<!-- AUTO:{name} -->\n{REGISTRY[name](ctx).strip()}\n<!-- AUTO:end -->"

    return BLOCK.sub(replace, text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Regenerate the AUTO blocks of the documentation")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--data", type=Path, default=None, help="artifact folder (default <root>/data)")
    parser.add_argument("--check", action="store_true", help="change nothing; exit 1 if any block is stale")
    args = parser.parse_args(argv)
    ctx = Context(args.root, args.data or args.root / "data")
    stale = 0
    for name in TARGETS:
        path = args.root / name
        if not path.is_file():
            continue
        before = path.read_text(encoding="utf-8")
        after = render_text(before, ctx, warn=lambda message, n=name: print(f"{n}: {message}", file=sys.stderr))
        if after == before:
            print(f"unchanged: {name}")
            continue
        stale += 1
        if not args.check:
            path.write_text(after, encoding="utf-8")
        print(f"{'stale' if args.check else 'updated'}: {name}")
    return 1 if args.check and stale else 0


if __name__ == "__main__":
    raise SystemExit(main())
