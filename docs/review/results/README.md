# Results imported from the other line: NOT results of this line's investigator

Every file in this folder except `submitted_*` was copied on 28 Nov 2026 from `deepak-m1shra/agentic-ai-capstone`, branch
`feature/upgrad-endpoints`, commit `4ce7355`. They were produced by **that line's systems** (Rule-based baseline
`rca.agent.rule_baseline`, Single-prompt baseline, Agent without retrieval, Full agent, agent v2), run through its harness
on the frozen gold sets `eval/` (80 incidents: 20 dev, 60 held-out) and `eval_b/` (60, fresh seed), with Qwen3-8B on the
upGrad gateway. None of these systems is ported to this branch. The code that produced them is in that repository; this
branch holds only the harness, the scoring policy and the gold sets. All data is synthetic.

Already used on eval_b by that line (aggregates only, here): `fresh_rules_metrics.json`, `fresh_agent_metrics.json`,
`fresh_agent_v2_metrics.json`, `agent_v2_fresh_comparisons.json`. Nobody tunes this line's investigator on them.

Files named `submitted_*` will be written by `tools/paired_compare_submitted.py` from runs of **this** line's investigator
(`docs/review/EVAL_PLAN_THEIRS.md`). None exists yet.
