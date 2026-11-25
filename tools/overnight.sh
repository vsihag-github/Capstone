#!/usr/bin/env bash
# Everything that is left to run on the model key, one after another, each result pushed as an aggregate:
#   1. the agent without retrieval on the held-out set (the agent itself is already saved)
#   2. the reranker and chunking comparison on dev-anchored retrieval queries (index B build + LLM reranker)
#
#   bash tools/overnight.sh "<your name>"        # about 1.5 to 3 hours, depending on how slow the shared endpoint is
#
# One request at a time on the key: nothing else may use it meanwhile. Stops at the first error and says where.
set -euo pipefail
NAME="${1:?usage: bash tools/overnight.sh \"<your name>\"}"
cd "$(dirname "$0")/.."
KEEP=""; command -v caffeinate >/dev/null && KEEP="caffeinate -dims"

echo "### step 1: held-out run of the agent without retrieval"
bash tools/finish_heldout.sh "$NAME"

echo "### step 2: reranker and chunking comparison (dev-anchored queries only)"
if pgrep -f "rca eval-run" >/dev/null; then echo "STOP: an eval run is still going"; exit 1; fi
uv run --env-file .env python tools/make_ablation_queries.py
$KEEP uv run --env-file .env python -m rca.rag.ablation --queries data/eval/retrieval_queries_dev.jsonl --corpus corpus \
  --build-b --rerank --out data/eval/retrieval_ablation.json
cp data/eval/retrieval_ablation.json docs/review/results/retrieval_ablation_dev.json
git add docs/review/results/retrieval_ablation_dev.json
git commit -q -m "Reranker and chunking comparison on dev-anchored queries (aggregate)" || echo "(nothing new to commit)"
git pull -q --no-rebase origin feature/upgrad-endpoints
git push -q origin feature/upgrad-endpoints
echo "### all done: pushed the agent-without-retrieval result and the retrieval ablation"
