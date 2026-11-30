# Result files

Two groups. All data is synthetic.

## This repository's investigator

Aggregates only; item-level rows stay out of git (see `tools/publish_results.py`). Produced by the tools named below, from the runs described in
`docs/EVALUATION_REPORT.md`.

| File | What it holds | Made by |
|---|---|---|
| `submitted_eval_b_metrics.json` | the one held-out run on `eval_b`: pass rate, abstention, by family, calibration, cost | `tools/eval_run.py`, then `tools/publish_results.py` |
| `submitted_fresh_comparison.json` | the paired comparison with the rule-based baseline | `tools/paired_compare_submitted.py` |
| `submitted_reasoning_eval_b.json` | citation validity and ranking quality | `tools/reasoning_metrics.py` |
| `submitted_retrieval_eval.json` | the retrieval layer, leave-one-out on the corpus | `tools/eval_retrieval.py` |
| `submitted_taxonomy_eval_b.json` | failure pre-labels (counts only) | `tools/taxonomy_counts.py` |
| `submitted_dev_v3_metrics.json`, `submitted_dev_v3_scored.jsonl` | the last practice run (20 incidents, 10 passed) | `tools/eval_run.py --split dev` |

## The other implementation (`deepak-m1shra/agentic-ai-capstone`, commit `4ce7355`)

Produced by that implementation's own systems on the same gold sets, with the same scoring policy. They are kept because documents here quote them.
None of those systems is part of this repository.

| File | What it holds | Quoted in |
|---|---|---|
| `fresh_rules_metrics.json` | its rule-based baseline on `eval_b`: pass 0.73, abstention 0.85. This is the baseline of the paired comparison | the evaluation and technical reports |
| `rules_heldout_rescored.json` | the same baseline on the 60 held-out incidents of `eval/`, after the scoring policy: pass 0.77, abstention 0.80 | `docs/PROJECT_GUIDE.md` |
| `prompt_heldout_rescored.json` | its single-prompt baseline on the same incidents: pass 0.63, abstention 0.30 | the technical report, `docs/PROJECT_GUIDE.md` |
| `agent_run1_heldout_rescored.json` | its agent on the same incidents: pass 0.78 | `docs/PROJECT_GUIDE.md` |
| `fresh_agent_metrics.json`, `fresh_agent_v2_metrics.json`, `agent_v2_fresh_comparisons.json` | its agent versions run on `eval_b` before this evaluation, which is why `eval_b` was already used (see `docs/review/EVAL_PLAN_THEIRS.md`) | the evaluation plan |

The rescored files apply the scoring policy of `spec/scoring_policy.toml`; the first-pass numbers differ slightly (for example abstention 0.85 against 0.80
for the baseline). Other result files of that implementation were removed in the final cleanup of 30 Nov 2026 and remain in the git history.
