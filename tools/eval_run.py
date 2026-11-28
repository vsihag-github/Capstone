#!/usr/bin/env python3
"""`rca eval-run` of the other line, without touching this line's CLI: run one system on one split of a frozen gold set.

    uv run --env-file .env python tools/eval_run.py --split dev --system submitted --eval-dir eval --limit 5
    uv run --env-file .env python tools/eval_run.py --split heldout --system submitted --eval-dir eval_b \
        --runs-dir data/eval/runs_b --config docs/review/configs/submitted-frozen-v1.json --confirmed-by "<name>"

Held-out runs are guarded by `rca.harness.guards` (freeze tag, config tag, scoring policy hash, one run, a named person).
"""

import argparse
import sys

from rca.harness import run


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--split", choices=("dev", "heldout"), default="dev")
    parser.add_argument("--system", required=True, help="submitted (this line); the other line's systems are not ported")
    parser.add_argument("--eval-dir", default="eval")
    parser.add_argument("--runs-dir", default="data/eval/runs")
    parser.add_argument("--config", help="held-out only: the frozen configuration file")
    parser.add_argument("--confirmed-by", help="held-out only: the person who starts the run")
    parser.add_argument("--rerun", action="store_true", help="held-out only: a second run, after an infrastructure failure")
    parser.add_argument("--limit", type=int, help="dev only: the first N items")
    parser.add_argument("--fresh", action="store_true", help="dev only: do not resume")
    parser.add_argument("--base", help="a ready base history folder for the worlds (else one is built)")
    return run.main(parser.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
