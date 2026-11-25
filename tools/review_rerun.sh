#!/usr/bin/env bash
# Re-run the three model systems on the 20 dev incidents so that each output keeps the evidence it saw (the review sheet and the judge
# need it). The runs go to data/eval/runs_review, so the dev results already recorded are not touched. Model replies come from the
# response cache where the request is identical, so this is much faster than the first dev runs. Dev split only: no guard involved.
#   bash tools/review_rerun.sh && bash tools/judge_prep.sh
set -euo pipefail
cd "$(dirname "$0")/.."
KEEP=""; command -v caffeinate >/dev/null && KEEP="caffeinate -dims"
if pgrep -f "rca eval-run" >/dev/null; then echo "STOP: another eval run is going (one request at a time on the key)"; exit 1; fi
OUT=data/eval/runs_review
run() { $KEEP uv run --env-file .env rca eval-run --split dev --runs-dir "$OUT" --fresh "$@"; }
echo "### 1/3 single prompt, strategy a (the dev choice)"
run --system prompt --strategy a --prompt-config docs/review/configs/prompt_dev_choice.json
echo "### 2/3 agent (frozen dev-final config)"
RCA_AGENT_CONFIG=docs/review/configs/dev-final-v1.json run --system agent
echo "### 3/3 agent without retrieval (frozen dev-final config)"
RCA_AGENT_CONFIG=docs/review/configs/dev-final-v1.json run --system agent-no-rag
echo "### done: $OUT"
