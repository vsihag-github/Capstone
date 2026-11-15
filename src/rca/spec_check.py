"""`rca spec-check`: runs the specification checks and prints a short report (plan step 1). Exit code 1 if any check fails."""

from collections.abc import Callable
from pathlib import Path

from rca.core.spec import Spec, SpecError, load_spec
from rca.core.spec.checks import CheckResult, run_checks


def facts(spec: Spec) -> list[str]:
    """A few numbers that make the world concrete: what the specification says before any code runs it."""
    shop, lat = spec.shop, spec.shop.latency.quantiles()
    factors = shop.factors()
    return [
        f"{shop.scale.searches_per_hour:,} searches an hour, about {shop.scale.sessions_per_hour:,.0f} sessions; "
        f"KPI {shop.overall_kpi():.2%} (click {shop.scale.click_share:.0%} x cart {shop.scale.cart_per_click:.0%})",
        "segment factors: "
        + "; ".join(f"{dim} " + ", ".join(f"{k} {v:.2f}" for k, v in group.items()) for dim, group in factors.items()),
        f"latency: p50 {lat['p50']:.0f} ms, p95 {lat['p95']:.0f} ms, p99 {lat['p99']:.0f} ms, "
        f"timeouts {lat['timeout_share']:.3%}",
        f"{len(spec.causes.cause)} causes with {len(spec.causes.all_signals())} signals; {len(spec.tools.tool)} tools; "
        f"{len(spec.actions.action)} actions; ranker v1 to v{len(spec.ranker.versions)}",
        f"{len(spec.checklist.incident)} scripted incidents; tuning set {spec.generator.tuning.size}, "
        f"held-out set {spec.generator.heldout.size}",
        f"{len(spec.documents.document)} reference documents; {len(spec.artifacts.templates.items)} text templates",
    ]


def report(results: list[CheckResult], spec: Spec | None = None, out: Callable[[str], None] = print) -> int:
    """Print one line per check, the problems under each failed check, and the summary. Returns the exit code."""
    for result in results:
        out(f"{'ok  ' if result.ok else 'FAIL'}  {result.what}")
        for problem in result.problems:
            out(f"        - {problem}")
        for warning in result.warnings:
            out(f"        ! {warning}")
    failed = [r for r in results if not r.ok]
    if spec is not None and not failed:
        out("")
        out("What the specification says:")
        for line in facts(spec):
            out(f"  {line}")
    out("")
    out(
        f"spec-check: {len(results) - len(failed)} of {len(results)} checks passed"
        + (" (all good)" if not failed else f"; {len(failed)} failed")
    )
    return 1 if failed else 0


def run(spec_dir: Path | None = None, out: Callable[[str], None] = print) -> int:
    try:
        spec = load_spec(spec_dir)
    except SpecError as err:
        out(f"FAIL  the specification cannot be loaded: {err}")
        out("")
        out("spec-check: the specification cannot be loaded")
        return 1
    return report(run_checks(spec), spec, out)
