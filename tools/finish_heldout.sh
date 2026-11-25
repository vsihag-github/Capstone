#!/usr/bin/env bash
# The last two held-out runs (agent, then agent without retrieval), each saved and pushed as an aggregate only.
#
#   bash tools/finish_heldout.sh "<your name>"                   # both runs, about 30 to 60 minutes
#   bash tools/finish_heldout.sh "<your name>" --skip-no-rag     # only the agent
#
# Needs the tag dev-final-v1 (the frozen agent configuration) and a model key in .env. Each system runs exactly once: the harness
# refuses a second run. Only docs/review/results/<name>.json (aggregate metrics, no per-item rows) is committed and pushed.
set -euo pipefail
NAME="${1:?usage: bash tools/finish_heldout.sh \"<your name>\" [--skip-no-rag]}"
SKIP="${2:-}"
cd "$(dirname "$0")/.."
CONFIG=docs/review/configs/dev-final-v1.json

git rev-parse -q --verify refs/tags/dev-final-v1 >/dev/null || { echo "STOP: the tag dev-final-v1 does not exist yet; create it first"; exit 1; }
export RCA_AGENT_CONFIG="$CONFIG"
KEEP=""; command -v caffeinate >/dev/null && KEEP="caffeinate -dims"

run_one() {
  local system="$1" out="$2"
  local metrics="data/eval/runs/heldout/$system/heldout-run-1/metrics.json"
  if [ -f "$metrics" ]; then
    echo "=== $system: already run, saving its aggregate ==="
  else
    if pgrep -f "rca eval-run" >/dev/null; then
      echo "STOP: an eval run is still going (check with: pgrep -fl 'rca eval-run'); wait for it to finish, then run this script again"
      exit 1
    fi
    echo "=== $system: held-out run (one time) ==="
    $KEEP uv run --env-file .env rca eval-run --split heldout --system "$system" --config "$CONFIG" --confirmed-by "$NAME"
  fi
  cp "$metrics" "docs/review/results/$out"
  git add "docs/review/results/$out"
  git commit -q -m "Held-out metrics: $system (aggregate only)" || echo "(nothing new to commit for $system)"
  git pull -q --no-rebase origin feature/upgrad-endpoints
  git push -q origin feature/upgrad-endpoints
  echo "pushed docs/review/results/$out"
}

run_one agent agent_heldout_metrics.json
if [ "$SKIP" != "--skip-no-rag" ]; then run_one agent-no-rag agent_no_rag_heldout_metrics.json; fi
echo "=== done: nothing else to run for the held-out set ==="
