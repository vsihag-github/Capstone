#!/usr/bin/env bash
# The pre-registered runs on the fresh held-out set eval_b (docs/review/AGENT_V2_PROTOCOL.md section 5), once each, in order.
#   bash tools/agent_v2_fresh.sh "<your name>" rules      # no model, no key: can run first, while the key is busy elsewhere
#   bash tools/agent_v2_fresh.sh "<your name>" agent-v2   # needs the key and the tag dev-final-v2
#   bash tools/agent_v2_fresh.sh "<your name>" agent      # optional: v1 unchanged, for S2/S3
#   bash tools/agent_v2_fresh.sh "<your name>" compare    # aggregates only -> docs/review/results/agent_v2_fresh_comparisons.json
# Never re-runs a system: the held-out lock refuses a second run (a second run needs --rerun and a reason in deviations.md).
set -euo pipefail
NAME="${1:?usage: bash tools/agent_v2_fresh.sh \"<your name>\" rules|agent-v2|agent|compare}"
WHAT="${2:?say which: rules, agent-v2, agent or compare}"
RERUN=""; [ "${3:-}" = "--rerun" ] && RERUN="--rerun"   # only after an infrastructure failure, with the reason in docs/deviations.md
cd "$(dirname "$0")/.."
RUNS=data/eval/runs_b
tag() { git rev-parse -q --verify "refs/tags/$1" >/dev/null || { echo "STOP: the tag $1 is missing"; exit 1; }; }
tag eval-b-frozen-v1
uv run python -m rca.harness.fresh --verify --out eval_b >/dev/null || { echo "STOP: eval_b differs from its manifest"; exit 1; }
if pgrep -f "rca eval-run" >/dev/null; then echo "STOP: an eval run is going (one request at a time)"; exit 1; fi
KEEP=""; command -v caffeinate >/dev/null && KEEP="caffeinate -dims"
BASE=""; [ -f data/base_b/catalog.db ] && BASE="--base data/base_b"
case "$WHAT" in
  rules)
    tag rules-frozen-v1
    $KEEP uv run rca eval-run --split heldout --system rules --eval-dir eval_b --runs-dir "$RUNS" $BASE \
      --config docs/review/configs/rules-frozen-v1.json --confirmed-by "$NAME" $RERUN ;;
  agent-v2|agent)
    if [ "$WHAT" = agent-v2 ]; then CONFIG=docs/review/configs/dev-final-v2.json; tag dev-final-v2;
    else CONFIG=docs/review/configs/dev-final-v1.json; tag dev-final-v1; fi
    [ -f data/corpus.db ] || { echo "STOP: data/corpus.db is missing (uv run rca build-corpus --allow-incomplete)"; exit 1; }
    RCA_AGENT_CONFIG="$CONFIG" $KEEP uv run --env-file .env rca eval-run --split heldout --system "$WHAT" --eval-dir eval_b \
      --runs-dir "$RUNS" $BASE --config "$CONFIG" --confirmed-by "$NAME" $RERUN ;;
  compare)
    uv run python tools/paired_compare_b.py --runs-dir "$RUNS"   # also copies each system's metrics.json
    echo "aggregates written under docs/review/results/ (fresh_*_metrics.json, agent_v2_fresh_comparisons.json): commit them" ;;
  *) echo "unknown: $WHAT"; exit 2 ;;
esac
