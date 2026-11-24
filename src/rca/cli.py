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
    ("setup-model", "0", "fetch the embedding model once and check its hash"),
    ("start", "0", "start the world and the investigator"),
    ("preflight", "0", "check this machine is ready (grows in step 13)"),
    ("spec-check", "1", "validate the shop specification"),
    ("build-catalog", "1 to 3", "build the product catalog and relevance labels"),
    ("backfill", "3", "generate the seven days of history"),
    ("calibrate", "3", "calibrate the shop's baseline numbers"),
    ("kpi", "3", "print the last final buckets of the KPI and its stage rates"),
    ("tune-detector", "4", "tune the detector on the history"),
    ("inject", "2", "inject a fault into the running shop"),
    ("configure-model", "7", "set up a private local model connection"),
    ("close-incident", "4", "manually close one detector incident (local demo operator)"),
    ("build-corpus", "6", "build the retrieval corpus and index"),
    ("eval-generate", "11", "generate the evaluation incident sets"),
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
    from rca.setup_model import ModelSetupError, setup_model

    try:
        print(setup_model(Path(args.models_dir)))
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


def _configure_model(args: argparse.Namespace) -> int:
    from rca.configure_model import run

    return run(args.check, args.data_dir)


def _close_incident(args: argparse.Namespace) -> int:
    from rca import close_incident

    return close_incident.run(args.incident_id, args.reason, args.confirm, args.port)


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
    parsers["start"].add_argument("--demo-mode", action="store_true", help="investigations wait for the presenter to press Start")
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
    configure_parser = parsers["configure-model"]
    configure_parser.add_argument("--check", action="store_true", help="validate private settings without showing the key")
    configure_parser.add_argument("--data-dir", help="where private settings go (default RCA_DATA_DIR or ./data)")
    close_parser = parsers["close-incident"]
    close_parser.add_argument("incident_id", type=int, help="numeric detector incident ID (not a CL- label)")
    close_parser.add_argument("--reason", help="why this incident should be closed (recorded in the audit trail)")
    close_parser.add_argument("--confirm", action="store_true", help="actually close; without this, preview only")
    close_parser.add_argument("--port", type=int, help="investigator port (default RCA_INVESTIGATOR_PORT)")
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

    handlers = {
        "start": _start,
        "setup-model": _setup_model,
        "preflight": _preflight,
        "gen-edge-stubs": _gen_edge_stubs,
        "spec-check": _spec_check,
        "build-catalog": _build_catalog,
        "inject": _inject,
        "configure-model": _configure_model,
        "close-incident": _close_incident,
        "backfill": _backfill,
        "calibrate": _calibrate,
        "tune-detector": _tune_detector,
        "kpi": _kpi,
        "build-corpus": _build_corpus,
    }
    for name, step, _ in COMMANDS:
        parsers[name].set_defaults(run=handlers.get(name) or _not_built(name, step))
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
