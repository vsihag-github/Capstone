#!/usr/bin/env bash
# One command for the rest of the agent v2 experiment (docs/review/AGENT_V2_PROTOCOL.md sections 3 to 5):
#   freeze the untuned v2 (no tuning iterations), run the fresh set once for v2 and once for v1, then the pre-registered comparisons.
#   bash tools/v2_wrapup.sh "<your name>"        # about 1 to 1.5 hours of key time at normal speed; one request at a time
# Stops at the first problem and says where. Never re-runs a system (the held-out lock refuses it).
set -euo pipefail
NAME="${1:?usage: bash tools/v2_wrapup.sh \"<your name>\"}"
cd "$(dirname "$0")/.."
UNTUNED=1be8dda65af4cb05473a4cf4d9ca371526698a5668bd7c961a545098243035a6
git rev-parse -q --verify refs/tags/eval-b-frozen-v1 >/dev/null || { echo "STOP: create the tag eval-b-frozen-v1 first"; exit 1; }
if pgrep -f "rca eval-run" >/dev/null; then echo "STOP: another eval run is going"; exit 1; fi
git pull -q --no-rebase origin feature/upgrad-endpoints

echo "### 1/5 freeze the untuned v2"
FROZEN=data/agent/agent_v2_untuned.json   # its own file, so an existing or edited data/agent/agent_v2.json cannot matter
rm -f "$FROZEN"
uv run python tools/agent_config.py --write-v2 "$FROZEN" | tee /tmp/v2_hash.txt
grep -q "$UNTUNED" /tmp/v2_hash.txt || { echo "STOP: the untuned v2 did not hash to $UNTUNED (is this the merged branch?)"; exit 1; }
if ! git rev-parse -q --verify refs/tags/dev-final-v2 >/dev/null; then
  uv run python tools/make_baseline_config.py --system agent-v2 --prompts-file "$FROZEN" | tee /tmp/v2_cfg.txt
  HASH=$(grep -o 'config_hash: [0-9a-f]\{64\}' /tmp/v2_cfg.txt | head -1 | grep -o '[0-9a-f]\{64\}')
  [ -n "$HASH" ] || { echo "STOP: no config hash printed"; exit 1; }
  python3 - "$HASH" <<'P'
import sys
p = "docs/review/AGENT_V2_PROTOCOL.md"
s = open(p, encoding="utf-8").read()
old = "* `dev-final-v2` config_hash: (filled by the person who tags it, before the fresh run)"
if old in s:
    open(p, "w", encoding="utf-8").write(s.replace(old, f"* `dev-final-v2` config_hash: `{sys.argv[1]}` (untuned v2, frozen with no tuning iteration; tag `dev-final-v2`)"))
P
  git add docs/review/configs/dev-final-v2.json docs/review/AGENT_V2_PROTOCOL.md docs/review/results/agent_v2_tuning_report.md
  git commit -q -m "Freeze dev-final-v2 (untuned v2, no tuning iteration; dev table)" || true
  git tag -a dev-final-v2 -m "Config frozen (synthetic). config_hash: $HASH"
  git push -q origin feature/upgrad-endpoints
fi

KEEP=""; command -v caffeinate >/dev/null && KEEP="caffeinate -dims"
echo "### 2/5 v2 on the fresh set (once)"
$KEEP bash tools/agent_v2_fresh.sh "$NAME" agent-v2
echo "### 3/5 v1 on the fresh set (once)"
$KEEP bash tools/agent_v2_fresh.sh "$NAME" agent
echo "### 4/5 pre-registered comparisons (aggregates only)"
bash tools/agent_v2_fresh.sh "$NAME" compare
echo "### 5/5 commit and push the aggregates and the tags"
git add docs/review/results/agent_v2_fresh_comparisons.json docs/review/results/fresh_*_metrics.json
git commit -q -m "Fresh held-out set: rules, agent-v2 and v1, pre-registered comparisons (aggregates only)" || true
git pull -q --no-rebase origin feature/upgrad-endpoints
git push -q origin feature/upgrad-endpoints
git push -q origin eval-b-frozen-v1 dev-final-v2
echo "### done: paste the printed comparison lines"
