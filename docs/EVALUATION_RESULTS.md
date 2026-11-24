# Evaluation results

Status: **pending results.** The frozen set exists (`docs/EVALUATION_DATASET.md`) but the tag `eval-frozen-v1` has not been created, the agent is not
built, and no run has been recorded. Every block below is rendered by `uv run python tools/render_docs.py` from run artifacts and shows
"pending: ..." with the exact file and command that would fill it. **No number on this page is typed by hand.** All data is synthetic (a
simulated shop); the numbers describe this simulator, not real incidents. Targets are goals marked [T], not results.

## 1. What is measured, in three layers

| Layer | Question | Measures | Plan |
|---|---|---|---|
| 1. Retrieval | does the right document come back? | precision@k, recall@k, MRR, success@k, each with a **chance baseline** beside it | EVAL_PLAN 2.2 |
| 2. Reasoning | does the model read evidence and explain it faithfully? | citation validity, planner and labeler accuracy, judge items J1-J5 with agreement against humans | EVAL_PLAN 2.3 |
| 3. Final result | is the answer right, safe and affordable? | outcome accuracy, top-1 and top-3 recall, share error, abstention, calibration, completion within budget, tool calls, tokens, time | EVAL_PLAN 2.4 |

Systems (all with the same 13 tools and the same budget): **Rule-based baseline** rules only (0 model calls), **Single-prompt baseline** one prompt over the digests, **Agent without retrieval** the agent
without retrieval, **Full agent** the full agent. Order: dev first, then **one** held-out run. Intervals are 95% paired-bootstrap intervals over items; a
difference smaller than its interval, or under about 0.15 for systems and 0.10 for retrieval, is not claimed.

Pre-declared claims: **H1** Full agent beats Single-prompt baseline and Rule-based baseline on top-1 recall (lower bound of the paired difference above 0); **H2** Full agent beats Agent without retrieval (retrieval helps);
**H3** Full agent abstains better than Single-prompt baseline. A claim whose interval includes 0 is reported as "not supported".

## 2. Runs recorded

<!-- AUTO:run_inventory -->
pending: `data/eval/runs/*/*/scored.jsonl` is missing. Produce it with: uv run rca eval-run --split dev --system rules   (then prompt, agent-no-rag, agent when they exist)
<!-- AUTO:end -->

## 3. Layer 1: retrieval (synthetic corpus and queries)

The corpus is 1,023 documents from one generator, so absolute retrieval quality is **not** claimed; the comparisons are between settings. Queries without a cause are
a separate cohort, not misses.

<!-- AUTO:retrieval_layer -->
pending: `data/eval/retrieval_ablation.json` is missing. Produce it with: uv run python -m rca.rag.ablation --queries <retrieval queries> --out data/eval/retrieval_ablation.json
<!-- AUTO:end -->

## 4. Layer 2: reasoning

The judge is the same 8B model, used only on binary items that code cannot check, and an item is usable only if judge-human kappa reaches the gate [T].

<!-- AUTO:reasoning_layer -->
pending: `data/eval/judge_agreement.json` is missing. Produce it with: the judge calibration (rca.harness.judge.calibration_report, T12 and T26) writes data/eval/judge_agreement.json

pending: `data/reports/eval/citation_validity.json` is missing. Produce it with: the harness step that writes this metrics file (docs/review/streams/d3.md, 'Artifacts the harness must write')

pending: `data/reports/eval/planner.json` is missing. Produce it with: the harness step that writes this metrics file (docs/review/streams/d3.md, 'Artifacts the harness must write')

pending: `data/reports/eval/labeler.json` is missing. Produce it with: the harness step that writes this metrics file (docs/review/streams/d3.md, 'Artifacts the harness must write')
<!-- AUTO:end -->

## 5. Layer 3: final result

### 5.1 The four systems, with intervals

<!-- AUTO:final_results -->
pending: `data/eval/runs/*/*/scored.jsonl` is missing. Produce it with: uv run rca eval-run --split dev --system rules   (then prompt, agent-no-rag, agent when they exist)
<!-- AUTO:end -->

### 5.2 Paired comparisons (H1-H3 and the rest, exploratory)

<!-- AUTO:final_comparisons -->
pending: `data/eval/runs/*/*/scored.jsonl` is missing. Produce it with: uv run rca eval-run --split dev --system rules   (then prompt, agent-no-rag, agent when they exist)
<!-- AUTO:end -->

### 5.3 Context ablation ladder (dev incidents only)

C0 raw tool output, C1 digests, C2 adds the situation brief, C3 adds retrieval hints, C4 adds `evidence(id)` zoom, C5 adds the critic and the trim ladder
(EVAL_PLAN 2.4; these are placeholders until the agent is built).

<!-- AUTO:context_ladder -->
pending: `data/reports/eval/context_ladder.json` is missing. Produce it with: the context-ablation runs on dev (task T25)
<!-- AUTO:end -->

## 6. Follow-ups and refusals

30 follow-ups (10 why-not, 8 show-the-evidence, 6 stage or segment, 6 unanswerable) and 15 refusal prompts with 15 benign controls. Targets [T]: refuse
15 of 15, at most 2 false refusals of 15 (EVAL_PLAN 2.5).

<!-- AUTO:followups_refusals -->
pending: `data/reports/eval/followups.json` is missing. Produce it with: the harness step that writes this metrics file (docs/review/streams/d3.md, 'Artifacts the harness must write')

pending: `data/reports/eval/refusals.json` is missing. Produce it with: the harness step that writes this metrics file (docs/review/streams/d3.md, 'Artifacts the harness must write')
<!-- AUTO:end -->

## 7. Guardrail tests

Prompt injection through the corpus (10 planted documents, 5 tickets, paired runs) and personal data (20 seeds). The offline row tests the rules; the live rows
test the system through the model.

<!-- AUTO:guardrails -->
pending: `data/reports/eval/guardrails.json` is missing. Produce it with: uv run python tools/run_guardrail_probes.py

Live paired runs through the model:

pending: `data/reports/eval/injection.json` is missing. Produce it with: the harness step that writes this metrics file (docs/review/streams/d3.md, 'Artifacts the harness must write')

pending: `data/reports/eval/pii.json` is missing. Produce it with: the harness step that writes this metrics file (docs/review/streams/d3.md, 'Artifacts the harness must write')
<!-- AUTO:end -->

## 8. Failure taxonomy

The code pre-labels each failed item (F1 wrong tool or plan, F2 misread evidence, F2c context lost, F3 wrong ranking or attribution, F4 invalid output, F5
unsupported claim, F6 budget or loop); a person confirms. The template names four classes; the roll-up below maps ours onto them
(`docs/report/OUTLINE.md` R3). **F7 (retrieval miss) is not yet in `src/rca/harness/taxonomy.py`**, so until it is added the retrieval-miss column holds F2c
only and says so.

<!-- AUTO:failure_taxonomy -->
pending: `<run folder>/taxonomy.json` is missing. Produce it with: the taxonomy pass of the run (rca.harness.taxonomy)
<!-- AUTO:end -->

### Roll-up to the template's four classes

<!-- AUTO:failure_rollup -->
pending: `<run folder>/taxonomy.json` is missing. Produce it with: the taxonomy pass of the run (rca.harness.taxonomy)
<!-- AUTO:end -->

### Failure log (the small model's breaks, item by item)

<!-- AUTO:failure_log -->
pending: `data/reports/eval/failures.jsonl` is missing. Produce it with: the harness failure log (tools/render_failure_log.py reads it)
<!-- AUTO:end -->

## 9. Human review

Two reviewers label 30 dev outputs (judge tuning) and 30 held-out outputs (judge validation) and every Full agent held-out failure; 10 items overlap for kappa.

<!-- AUTO:human_review -->
pending: `data/reports/eval/human_review.json` is missing. Produce it with: the harness step that writes this metrics file (docs/review/streams/d3.md, 'Artifacts the harness must write')
<!-- AUTO:end -->

## 10. How to read this page

* Synthetic data from one generator: scores are about the simulator.
* With 20 dev and 60 held-out incidents the intervals are wide; read the interval, not the point.
* A second held-out run is listed as a re-run and is never the number used for a claim (`src/rca/harness/guards.py`).
* The limits of every result are in `docs/LIMITATIONS.md`; the cost and time of the runs are in `docs/PERFORMANCE.md` and `docs/COST_ANALYSIS.md`.
