"""The one command-line tool, `rca` (plan step 0). Each later step fills in its own commands.

Until a step is built its commands print "not built yet (step N)" and exit with a non-zero code.
"""

import argparse
import sys
from dataclasses import replace
from pathlib import Path

from rca.core.config import get_settings

# name, the step that builds it, what it is for
COMMANDS = (
    ("setup-model", "0", "fetch the embedding model and the Qwen3 tokenizer once and check their hashes"),
    ("start", "0", "start the world and the investigator"),
    ("preflight", "0", "check this machine is ready (grows in step 13)"),
    ("spec-check", "1", "validate the shop specification"),
    ("build-catalog", "1 to 3", "build the product catalog and relevance labels"),
    ("backfill", "3", "generate the seven days of history"),
    ("calibrate", "3", "calibrate the shop's baseline numbers"),
    ("kpi", "3", "print the last final buckets of the KPI and its stage rates"),
    ("tune-detector", "4", "tune the detector on the history"),
    ("inject", "2", "inject a fault into the running shop"),
    ("build-corpus", "6", "build the retrieval corpus and index"),
    ("eval-generate", "11", "rebuild the world of one gold incident (rca.harness.snapshot)"),
    ("eval-freeze", "11", "write or verify the frozen gold set (rca.harness.freeze)"),
    ("eval-run", "11", "run the evaluation"),
    ("eval-review-pack", "11", "write the human review pack"),
    ("eval-judge-pack", "11", "write the offline-judge pack"),
    ("eval-judge-collect", "11", "collect the offline-judge answers"),
    ("eval-report", "11", "write the evaluation report"),
    ("record", "10", "record a replay"),
    ("gen-edge-stubs", "0", "write the failing edge-case test stubs"),
    ("test-report", "12", "write the edge-case test report"),
)


def _start(args: argparse.Namespace) -> int:
    from rca import launcher

    settings = get_settings()
    settings = replace(
        settings,
        data_dir=Path(args.data_dir) if args.data_dir else settings.data_dir,
        demo_mode=args.demo_mode or settings.demo_mode,
    )
    if args.backfill_if_needed and (settings.data_dir / "catalog.db").exists():
        from rca import backfill

        if backfill.run_if_needed(settings.data_dir):
            return 1
    return launcher.start(settings)


def _setup_model(args: argparse.Namespace) -> int:
    from rca.setup_model import ModelSetupError, setup_model, setup_qwen_tokenizer

    try:
        print(setup_model(Path(args.models_dir)))
        print(setup_qwen_tokenizer(Path(args.models_dir)))
    except ModelSetupError as err:
        print(f"setup-model failed: {err}", file=sys.stderr)
        return 1
    return 0


def _preflight(args: argparse.Namespace) -> int:
    from rca import preflight

    return preflight.report(preflight.run_checks(get_settings(), Path(args.models_dir)))


def _spec_check(args: argparse.Namespace) -> int:
    from rca import spec_check

    return spec_check.run(Path(args.spec_dir) if args.spec_dir else None)


def _build_catalog(args: argparse.Namespace) -> int:
    from rca.core.spec import SpecError, load_spec
    from rca.shop.catalog import build_catalog

    try:
        spec = load_spec()
    except SpecError as err:
        print(f"build-catalog failed: {err}", file=sys.stderr)
        return 1
    out = Path(args.out) if args.out else get_settings().data_dir / "catalog.db"
    meta = build_catalog(spec, out)
    print(f"wrote {out}: {meta['products']} products, {meta['queries']} queries, {meta['candidates']} candidates")
    if meta["seed_file_used"] == "yes":
        products, queries = float(meta["seed_share_products"]), float(meta["seed_share_queries"])
        print(f"seeded share from public data: products {products:.1%}, queries {queries:.1%}")
    else:
        print("seeded share 0%: spec/seed/seed.json is missing, so everything is generated (note it in docs/deviations.md)")
    return 0


def _inject(args: argparse.Namespace) -> int:
    from rca import inject

    return inject.run(args.incident, args.list, args.preview, args.reset, args.port)


def _calibrate(args: argparse.Namespace) -> int:
    from rca import calibrate

    return calibrate.main(args.catalog, write=not args.check, resolve=args.resolve)


def _tune_detector(args: argparse.Namespace) -> int:
    from rca import tune_detector

    return tune_detector.run(args.weeks, args.replicates, args.runs, args.seed, write=not args.check)


def _backfill(args: argparse.Namespace) -> int:
    from rca import backfill

    data_dir = Path(args.data_dir) if args.data_dir else get_settings().data_dir
    return backfill.run(data_dir, args.days, args.seed, args.scale)


def _kpi(args: argparse.Namespace) -> int:
    from rca import kpi

    return kpi.run(args.monitor, args.last, Path(args.data_dir) if args.data_dir else get_settings().data_dir, args.as_of)


def _build_corpus(args: argparse.Namespace) -> int:
    """Validate the dated corpus before touching an existing index; never download a model at build time."""
    from rca.core.spec import load_spec
    from rca.corpus.check import check

    corpus_dir = Path(args.corpus_dir)
    spec = load_spec()
    if args.review_pack:
        from rca.corpus.review import write_review_pack

        output = write_review_pack(corpus_dir, spec, Path(args.review_pack))
        print(f"wrote review pack {output} (not a completed review)")
        return 0
    errors = check(corpus_dir, spec, require_handwritten=not args.allow_incomplete)
    if errors:
        for error in errors[:30]:
            print(f"build-corpus: {error}", file=sys.stderr)
        print(f"build-corpus: {len(errors)} validation problem(s)", file=sys.stderr)
        return 1
    if args.allow_incomplete:
        print("WARNING: pilot-only corpus; team-authored records and human review are still missing", file=sys.stderr)
    if args.check:
        print(f"corpus checks passed ({corpus_dir})")
        return 0
    from rca.rag.index import build_index

    output = Path(args.out) if args.out else get_settings().data_dir / "corpus.db"
    try:
        version = build_index(corpus_dir, output)
    except (OSError, ValueError, RuntimeError) as err:
        print(f"build-corpus: {err}", file=sys.stderr)
        return 1
    print(f"wrote {output} (corpus version {version})")
    return 0


def _gen_edge_stubs(args: argparse.Namespace) -> int:
    from rca.edge_stubs import generate

    result = generate(Path(args.tests_dir))
    print(f"{result['items']} edge cases: wrote {result['written']} stub files, kept {result['kept']} already implemented.")
    return 0


def _eval_run(args: argparse.Namespace) -> int:
    from rca.harness import run

    return run.main(args)


def _eval_report(args: argparse.Namespace) -> int:
    from rca.harness import report

    return report.main(args)


def _eval_review_pack(args: argparse.Namespace) -> int:
    from rca.harness import review

    return review.main(args)


def _eval_generate(args: argparse.Namespace) -> int:
    from rca.harness import snapshot

    return snapshot.main(args.rest)


def _eval_freeze(args: argparse.Namespace) -> int:
    from rca.harness import freeze

    return freeze.main(args.rest)


def _not_built(name: str, step: str):
    def handler(_: argparse.Namespace) -> int:
        print(f"rca {name}: not built yet (step {step})", file=sys.stderr)
        return 2

    return handler


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rca", description="Autonomous RCA: a synthetic shop and its investigator.")
    sub = parser.add_subparsers(dest="command", metavar="<command>", required=True)
    parsers = {name: sub.add_parser(name, help=f"{purpose} (step {step})") for name, step, purpose in COMMANDS}

    parsers["start"].add_argument("--data-dir", help="where databases and logs go (default ./data)")
    parsers["start"].add_argument("--demo-mode", action="store_true", help="open the presenter's inject and reset routes")
    for name in ("setup-model", "preflight"):
        parsers[name].add_argument("--models-dir", default="models", help="where the embedding model lives (default ./models)")
    parsers["build-catalog"].add_argument("--out", help="where to write the catalog (default <data dir>/catalog.db)")
    parsers["spec-check"].add_argument("--spec-dir", help="the specification folder (default ./spec, or RCA_SPEC_DIR)")
    inject_parser = parsers["inject"]
    inject_parser.add_argument("incident", nargs="?", help="an incident of the checklist, for example CL-01")
    inject_parser.add_argument("--list", action="store_true", help="list the incidents")
    inject_parser.add_argument(
        "--preview", action="store_true", help="show what the incident would change, without changing anything"
    )
    inject_parser.add_argument("--reset", action="store_true", help="put the shop back to its baseline")
    inject_parser.add_argument("--port", type=int, help="the shop's port (default RCA_WORLD_PORT)")
    parsers["start"].add_argument(
        "--backfill-if-needed", action="store_true", help="make the seven days of history first, if there are none"
    )
    parsers["backfill"].add_argument(
        "--days", type=float, help="how many days to simulate (default: the specification's history days)"
    )
    parsers["backfill"].add_argument("--seed", type=int, help="the random seed (default: the specification's history seed)")
    parsers["backfill"].add_argument(
        "--scale", type=float, default=1.0, help="a fraction of the crowd, for quick tries (default 1)"
    )
    parsers["backfill"].add_argument("--data-dir", help="where the shop's files are (default ./data)")
    parsers["calibrate"].add_argument("--catalog", help="the catalog to calibrate on (default: catalog.db in the data folder)")
    parsers["calibrate"].add_argument("--check", action="store_true", help="only check that every target is met; write nothing")
    parsers["calibrate"].add_argument("--resolve", action="store_true", help="also re-derive the sensitivities (several minutes)")
    parsers["tune-detector"].add_argument("--weeks", type=int, default=12, help="weeks of fault-free simulation (default 12)")
    parsers["tune-detector"].add_argument("--replicates", type=int, default=24, help="independent fault-free paths (default 24)")
    parsers["tune-detector"].add_argument(
        "--runs", type=int, default=300, help="fault onsets per cell of the delay table (default 300)"
    )
    parsers["tune-detector"].add_argument("--seed", type=int, default=7, help="the random seed (default 7)")
    parsers["tune-detector"].add_argument("--check", action="store_true", help="tune and report, but write nothing")
    parsers["kpi"].add_argument("--monitor", default="all", help="a series (kpi, click_share, ...) or all (default)")
    parsers["kpi"].add_argument("--last", type=int, default=12, help="how many final buckets to print (default 12)")
    parsers["kpi"].add_argument("--data-dir", help="where telemetry.db is (default ./data)")
    parsers["kpi"].add_argument("--as-of", help="read as of this UTC time, for example 2026-11-15T12:00 (default now)")
    parsers["gen-edge-stubs"].add_argument("--tests-dir", default="tests", help="the tests folder (default ./tests)")
    parsers["build-corpus"].add_argument("--corpus-dir", default="corpus", help="dated Markdown corpus (default ./corpus)")
    parsers["build-corpus"].add_argument("--out", help="output index (default <data dir>/corpus.db)")
    parsers["build-corpus"].add_argument("--review-pack", help="write reproducible review packet (does not count as review)")
    parsers["build-corpus"].add_argument("--check", action="store_true", help="validate without writing an index")
    parsers["build-corpus"].add_argument(
        "--allow-incomplete", action="store_true", help="pilot only: permit missing team-authored records; not step-6 acceptance"
    )

    run = parsers["eval-run"]
    run.add_argument("--split", choices=("dev", "heldout"), default="dev", help="dev (default) or heldout (guarded, runs once)")
    run.add_argument("--system", required=True, help="rules, prompt, agent-no-rag or agent")
    run.add_argument("--eval-dir", default="eval", help="the frozen gold folder (default eval)")
    run.add_argument("--runs-dir", default="data/eval/runs", help="where run folders go (default data/eval/runs)")
    run.add_argument("--config", help="held-out only: the frozen configuration file; its hash must equal the system's config tag")
    run.add_argument("--confirmed-by", help="held-out only: the human who confirms the start (written to the run log)")
    run.add_argument("--rerun", action="store_true", help="held-out only: a second run (heldout-run-2)")
    run.add_argument("--limit", type=int, help="dev only: run the first N items")
    run.add_argument("--fresh", action="store_true", help="dev only: do not resume; start the run folder again")
    run.add_argument("--base", help="a ready base history folder for the worlds (else one is built, about 40 s)")
    run.add_argument("--strategy", choices=("a", "b", "c"), help="prompt: a few-shot, b chain-of-thought vote, c decomposition")
    run.add_argument("--prompt-config", help="prompt, dev only: JSON file of prompts and knobs (default: the module's own)")
    report = parsers["eval-report"]
    report.add_argument("--runs-dir", default="data/eval/runs", help="where run folders are (default data/eval/runs)")
    report.add_argument("--eval-dir", default="eval", help="the gold folder (for the judge and review artifacts)")
    report.add_argument("--out", default="data/eval/RESULTS.md", help="the Markdown report to write")
    pack = parsers["eval-review-pack"]
    pack.add_argument("--run", dest="runs", action="append", required=True, help="a run folder (repeat for several systems)")
    pack.add_argument("--out", default="data/eval/review", help="where the pack goes (default data/eval/review)")
    pack.add_argument("--size", type=int, default=30, help="outputs per rater (default 30)")
    pack.add_argument("--overlap", type=int, default=10, help="outputs both raters see, for kappa (default 10)")
    pack.add_argument("--seed", type=int, default=1, help="the sampling seed (default 1)")

    handlers = {
        "eval-generate": _eval_generate,
        "eval-freeze": _eval_freeze,
        "eval-run": _eval_run,
        "eval-report": _eval_report,
        "eval-review-pack": _eval_review_pack,
        "start": _start,
        "setup-model": _setup_model,
        "preflight": _preflight,
        "gen-edge-stubs": _gen_edge_stubs,
        "spec-check": _spec_check,
        "build-catalog": _build_catalog,
        "inject": _inject,
        "backfill": _backfill,
        "calibrate": _calibrate,
        "tune-detector": _tune_detector,
        "kpi": _kpi,
        "build-corpus": _build_corpus,
    }
    for name, step, _ in COMMANDS:
        parsers[name].set_defaults(run=handlers.get(name) or _not_built(name, step))
    return parser


PASSTHROUGH = ("eval-generate", "eval-freeze")  # the option lists live in the harness modules, which parse their own arguments


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args, rest = parser.parse_known_args(argv)
    if rest and args.command not in PASSTHROUGH:
        parser.error(f"unrecognized arguments: {' '.join(rest)}")
    args.rest = rest
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
