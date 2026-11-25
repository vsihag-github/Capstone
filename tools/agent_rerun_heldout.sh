#!/usr/bin/env bash
# Held-out run 2 of the Full agent, now that retrieval is really connected (deviation 25 Nov: the first run had no document index).
#   bash tools/agent_rerun_heldout.sh "<your name>"        # about 1 hour; one request at a time on the key
# The configuration is unchanged (tag dev-final-v1); the harness writes heldout-run-2 next to run 1. Only the aggregate is pushed.
set -euo pipefail
NAME="${1:?usage: bash tools/agent_rerun_heldout.sh \"<your name>\"}"
cd "$(dirname "$0")/.."
CONFIG=docs/review/configs/dev-final-v1.json
git rev-parse -q --verify refs/tags/dev-final-v1 >/dev/null || { echo "STOP: the tag dev-final-v1 is missing"; exit 1; }
[ -f data/corpus.db ] || { echo "STOP: data/corpus.db is missing (run: uv run rca build-corpus --allow-incomplete; a clean checkout has no team-authored records)"; exit 1; }
if pgrep -f "rca eval-run" >/dev/null; then echo "STOP: an eval run is going"; exit 1; fi
KEEP=""; command -v caffeinate >/dev/null && KEEP="caffeinate -dims"
METRICS=data/eval/runs/heldout/agent/heldout-run-2/metrics.json
if [ ! -f "$METRICS" ]; then
  RCA_AGENT_CONFIG="$CONFIG" $KEEP uv run --env-file .env rca eval-run --split heldout --system agent --config "$CONFIG" \
    --confirmed-by "$NAME" --rerun
fi
python3 - <<'P'
import json
rows = [json.loads(l) for l in open("data/eval/runs/heldout/agent/heldout-run-2/items.jsonl")]
used = sum("search_docs" in ((r.get("trace") or {}).get("tools_called") or []) for r in rows)
print(f"run 2: {len(rows)} items, {used} called search_docs")
P
cp "$METRICS" docs/review/results/agent_with_retrieval_heldout_metrics.json
git add docs/review/results/agent_with_retrieval_heldout_metrics.json
git commit -q -m "Held-out run 2 of the Full agent with retrieval connected (aggregate only)" || echo "(nothing new to commit)"
git pull -q --no-rebase origin feature/upgrad-endpoints
git push -q origin feature/upgrad-endpoints
echo "pushed docs/review/results/agent_with_retrieval_heldout_metrics.json"
