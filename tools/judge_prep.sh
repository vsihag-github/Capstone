#!/usr/bin/env bash
# Build the 30-output labelling sheet from the review re-runs (tools/review_rerun.sh -> data/eval/runs_review/dev/<system>) (no key needed), then open it.
#   bash tools/judge_prep.sh
# Fill data/eval/review/rater_a.csv: columns J1..J5 and would_act with 1 or 0 (README.txt in the same folder has the rubric).
# Do not open key.json. A second person fills rater_b.csv (same 30 outputs) if there is one; delete it if not.
set -euo pipefail
cd "$(dirname "$0")/.."
RUNS=()
for system in prompt-a prompt agent agent-no-rag; do
  dir="data/eval/runs_review/dev/$system"
  [ -f "$dir/items.jsonl" ] && [ -f "$dir/scored.jsonl" ] && RUNS+=(--run "$dir")
done
[ ${#RUNS[@]} -gt 0 ] || { echo "no run folders under data/eval/runs_review/dev: run tools/review_rerun.sh first"; exit 1; }
uv run rca eval-review-pack "${RUNS[@]}" --out data/eval/review --size 30 --overlap 30
echo "fill data/eval/review/rater_a.csv (1 or 0 in J1-J5 and would_act), about 15-20 minutes"
command -v open >/dev/null && open data/eval/review || true
