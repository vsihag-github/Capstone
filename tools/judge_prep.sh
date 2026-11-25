#!/usr/bin/env bash
# Build the 30-output labelling sheet from the latest dev run of each system (no key needed), then open it.
#   bash tools/judge_prep.sh
# Fill data/eval/review/rater_a.csv: columns J1..J5 and would_act with 1 or 0 (README.txt in the same folder has the rubric).
# Do not open key.json. A second person fills rater_b.csv (same 30 outputs) if there is one; delete it if not.
set -euo pipefail
cd "$(dirname "$0")/.."
RUNS=()
for system in prompt agent agent-no-rag; do
  latest=$(ls -dt data/eval/runs/dev/$system/*/ 2>/dev/null | head -1 || true)
  [ -n "$latest" ] && [ -f "${latest}items.jsonl" ] && [ -f "${latest}scored.jsonl" ] && RUNS+=(--run "${latest%/}")
done
[ ${#RUNS[@]} -gt 0 ] || { echo "no dev run folders with items.jsonl and scored.jsonl under data/eval/runs/dev"; exit 1; }
uv run rca eval-review-pack "${RUNS[@]}" --out data/eval/review --size 30 --overlap 30
echo "fill data/eval/review/rater_a.csv (1 or 0 in J1-J5 and would_act), about 15-20 minutes"
command -v open >/dev/null && open data/eval/review || true
