#!/usr/bin/env bash
# Run the practice (dev) incidents three times on the same code and compare the runs.
# Needs .env with the endpoint settings. About 20 minutes in all. Does not touch the held-out set.
#   bash tools/repeat_dev_runs.sh
set -euo pipefail
cd "$(dirname "$0")/.."
for n in 1 2 3; do
  uv run --env-file .env python tools/eval_run.py --split dev --system submitted --fresh --runs-dir "data/eval/repeat/run$n"
done
uv run python tools/compare_dev_runs.py data/eval/repeat/run1 data/eval/repeat/run2 data/eval/repeat/run3
