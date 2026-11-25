#!/usr/bin/env bash
# Create a few fresh traces in Langfuse for the screenshots: the agent and the agent without retrieval on the first 3 dev incidents.
#   bash tools/langfuse_demo_traces.sh        # about 5 to 15 minutes, uses the model key (one request at a time); dev split only
# Needs LANGFUSE_BASE_URL, LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY in .env (check: uv run python tools/check_env.py --require tracing).
# Model replies come from the response cache where the request is identical, so those spans show cache_hit true. Output goes to
# data/eval/runs_langfuse, not to the recorded dev results.
set -euo pipefail
cd "$(dirname "$0")/.."
if pgrep -f "rca eval-run" >/dev/null; then echo "STOP: another eval run is going"; exit 1; fi
uv run python tools/check_env.py --require tracing
export RCA_AGENT_CONFIG=docs/review/configs/dev-final-v1.json
for system in agent agent-no-rag; do
  uv run --env-file .env rca eval-run --split dev --system "$system" --limit 3 --fresh --runs-dir data/eval/runs_langfuse
done
echo "done: open https://us.cloud.langfuse.com, Tracing, filter metadata investigation_id contains agent:dev:"
