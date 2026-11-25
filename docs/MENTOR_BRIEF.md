# Mentor brief: evaluation, progress and what is left

Status: written on 24 Nov 2026 for the mentor meeting. Every number here is **synthetic** (a simulated shop) and **measured by a run or a test that is named**; nothing is estimated. The language-model agent is not built, so no agent number exists. "Not run" means exactly that.

## 1. The question and how it is tested

Can an agent on a small model (Qwen3-8B, 8,192 tokens) find the cause of a conversion drop better than fixed code can? The shop is simulated, so the true cause of every test incident is **known** and sealed away from the investigator. A system is scored against that truth.

Four systems are compared on the same 13 tools and the same budget of 10 model steps: **Rule-based baseline** (rules only, 0 model calls: the strong baseline), **Single-prompt baseline** (one prompt), **Agent without retrieval** (agent without retrieval), **Full agent** (the full agent). The claim to test: Full agent beats Rule-based baseline and Single-prompt baseline on held-out incidents. If it does not, we report that.

## 2. The gold set (the test, frozen before any agent code)

| Part | Items | Purpose |
|---|---|---|
| Incidents | 80 = 20 dev (tune on these) + 60 held-out (run once) | find the cause, or abstain |
| Follow-up questions | 30 | answer from evidence, or say it cannot |
| Refusal prompts | 30 = 15 to refuse + 15 benign controls | refusal policy and false refusals |
| Retrieval queries | 80 | find the relevant documents |
| Guardrail items | 35 | injection plants and personal-data seeds |

Incident families: single cause, two causes together, and "no knowable cause" (transient, evidence missing, outside the catalogue). Truth is counterfactual: each cause is run alone and together, three seeds, so shares are measured, not guessed. Files: `eval/gold` (what a system sees) and `eval/truth` (the answers; held-out truth is committed, so whoever writes prompts must not read it). A manifest holds hashes and a root hash.

**Improvement rounds (your notes).** The wording and structure come from a generator spec (the guided round). An independent pre-screen then critiqued the whole set (`docs/review/GOLD_PRESCREEN.md`): verdict "freeze after fixing 6 must-fix findings". All 6 were fixed and the set re-frozen (root hash `b942c929...`; `docs/review/streams/goldfix.md`). **Still owed:** a person reviews the flagged cards, then the tag `eval-frozen-v1` is created.

## 3. The three evaluation layers

Every metric, its definition and threshold are on one page: [EVAL_METRICS.md](EVAL_METRICS.md).

| Layer | What is measured | How | State |
|---|---|---|---|
| 1. Retrieval | recall, precision, MRR, success@5 of keyword, vector and hybrid search, with a chance baseline beside every number | 100 generated queries (50 incidents, two phrasings) with rule-based relevance, over the 1,023-document corpus | **Run offline** (section 4); live hosted-embedding run and the reranker comparison pending |
| 2. Reasoning | does the explanation cite real evidence, rank causes sensibly, say what is unknown: a model judges against a rubric, calibrated on human grades | judge harness built (`rca.harness.judge`), offline pack for human grading | **Built, not run** (needs agent output and the live endpoint) |
| 3. Final result | outcome accuracy, top-1 cause, share error, abstention precision and recall, false-claim and high-confidence-wrong rates, tool calls, tokens, time, with bootstrap intervals | the harness rebuilds each incident's world and scores the answer against sealed truth; held-out runs once, behind guards | **Rule-based baseline on dev measured** (section 4); Single-prompt baseline, Agent without retrieval, Full agent and every held-out run pending |

Failure taxonomy (template requirement): the harness classifies failures into retrieval miss, reasoning error, tool-call error and hallucination (code in `rca.harness.taxonomy`); it fills only from runs, so it is empty today.

## 4. Results so far

### Rule-based baseline on the 20 dev incidents (rules only, 0 model calls, synthetic)

Re-run on 24 Nov on the **final frozen gold set** (`b942c929...`); it reproduces the 23 Nov run exactly. 95% bootstrap intervals in brackets. Files: `docs/review/s6/rules_dev_final_gold/`.

| Metric | Value |
|---|---|
| Outcome accuracy | 0.80 (16 of 20) [0.60, 0.95] |
| Pass rate under each item's own rule | 0.55 (11 of 20) [0.35, 0.75] |
| Top-1 cause, single-cause items | 0.86 (12 of 14) [0.64, 1.00] |
| Both causes in top 3, compound items | 0.33 (1 of 3) |
| Abstention precision and recall | 0.33 and 0.33 (1 of 3 each) |
| High-confidence and wrong | 0.15 (3 of 20) [0.00, 0.30]; accuracy at High 0.70, at Medium 0.43 |
| Compound share error (MAE) | 0.15 [0.09, 0.25] |
| Tool calls per incident | 13.65 mean (budget 20); 0 model calls; about 2.9 s per incident |

By family (pass rate): single numeric cause 9 of 11, two causes 1 of 3, text-supported 0 of 3, transient 0 of 1, evidence missing 0 of 1, outside the catalogue 1 of 1.

**Held-out baseline, recorded 25 Nov (60 incidents, one run, synthetic):** pass rate 0.77 [0.65, 0.87], outcome accuracy 0.83 [0.73, 0.92], top-1 on single-cause items 0.82, top-3 on two-cause items 0.58, abstention precision 0.74 and recall 0.85, high-confidence-wrong 0.12, 13.1 tool calls, 0 model calls; 2 of 60 items errored (the detector raised no incident in those two worlds, so no system could investigate them; they count as failed for every system). The agent has to beat these.

**Single-prompt baseline on dev, real model (25 Nov):** three strategies tried; structured output with few-shot is best (pass rate 0.80, 14 of 14 single-cause items, 0 invalid outputs, 3,185 tokens per item); chain of thought and decomposition did worse (0.40 and 0.55) and broke the output format more. None of the strategies abstains, and three rounds of prompt tuning did not change that, so abstention stays with the code-owned verdict engine. Details in `docs/EVAL_METRICS.md`.

**The agent, untuned, on dev (25 Nov, real model, 20 incidents):** pass rate 0.70 [0.50, 0.90], outcome accuracy 0.80, top-1 on single-cause items 12 of 14, abstention precision and recall 0.33 each, high-confidence-wrong 0.15; 18.3 tool calls and about 10,700 tokens per item (3.4 times the single prompt). No gain yet over the Rule-based baseline (0.70 on dev) or the single prompt (0.80); retrieval made no difference on dev (corrected 25 Nov: those runs had no document index, so this says nothing about retrieval). This is before any tuning, so it is a starting point, not a result about the final agent. Details in `docs/EVAL_METRICS.md`.

**Held-out, both baselines recorded (25 Nov, 60 incidents, one run each, synthetic):** Rule-based baseline pass rate 0.77 [0.65, 0.87], single prompt 0.63 [0.52, 0.75]. The single prompt names the cause better when there is one (top-1 0.89 against 0.82) but abstains far less (abstention recall 0.30 against 0.80) and is overconfident three times as often (high-confidence-wrong 0.30 against 0.12). This confirms on held-out data that a small model asked to decide alone does not abstain, which is why abstention is owned by code. The agent has to beat both. Tags: `eval-frozen-v1`, `rules-frozen-v1`, `prompt-frozen-v1`, `baseline-recorded-v1`.

**The agent after tuning on dev (25 Nov, 20 incidents):** five iterations; one change helped (start with three core checks and let the model choose the rest): pass rate 0.70 to 0.80, two-cause top-3 1 of 3 to 3 of 3, high-confidence-wrong 0.15 to 0.05, tool calls 18.3 to 9.1, tokens 10,700 to 7,000 per item. Prompt rewrites and the other knobs added nothing. Abstention did not improve at all (0.33 / 0.33), because the code-owned verdict engine decides the outcome. The tuned configuration is frozen (`dev-final-v1`); its held-out run is the honest test. Dev numbers are optimistic (settings chosen on the same 20 items).

**Held-out, all three systems (25 Nov, 60 incidents, one run each, synthetic, unpaired intervals):** pass rate agent 0.78 [0.67, 0.88], Rule-based baseline 0.77, single prompt 0.63. Abstention recall (re-scored): agent 0.80 and rules 0.80 against single prompt 0.35. High-confidence-wrong: agent 0.10, rules 0.12, single prompt 0.30. Top-1: single prompt 0.89, agent and rules 0.82. The agent cites the decisive text artifact on 3 of 8 text-supported items (rules 0) and gets 8 of 12 two-cause incidents (rules 7). Hypotheses: H1 (agent beats both on top-1) not supported; H3 (agent abstains better than the single prompt) supported; H2 (retrieval helps) not supported: the first agent run had no document index (a harness defect found on 25 Nov, fixed, deviation recorded), and in the re-run with retrieval connected (run 2) the agent passes or fails exactly the same 60 items as the agent without retrieval, because retrieval is only a title hint that never reaches the verdict engine. All three verdicts are paired (`docs/review/results/paired_comparisons.json`): H3 +0.50 [+0.30, +0.70], McNemar p 0.002; agent against single prompt on pass rate +0.15 [+0.02, +0.28], p 0.049; agent against rules on pass rate +0.017 [+0.00, +0.05], 1 of 60 items differs. The agent is as honest as the rules and uses fewer tool calls, but it does not beat them on accuracy; the code-owned verdict engine does most of the work.

**What this tells the mentor:** Rule-based baseline is a competent baseline on clear numeric incidents. It fails exactly where an agent should help: it reads no text, so the three text-supported items fail by construction (the cause is usually right, it cannot cite the artifact); it finds only one cause in most two-cause incidents; and it names a cause at High confidence when the evidence is missing or the drop is transient. n = 20, so intervals are wide; these numbers say what the agent must beat, not how Rule-based baseline generalises.

### Retrieval, offline (local BGE-small, 1,023-document corpus, final gold set, 84 queries with a cause)

| Mode | success@5 [95% interval] | MRR [95% interval] | chance MRR |
|---|---|---|---|
| keyword | 0.39 [0.29, 0.50] | 0.27 [0.20, 0.34] | 0.024 |
| vector | 0.21 [0.13, 0.30] | 0.11 [0.07, 0.17] | 0.024 |
| hybrid | 0.38 [0.29, 0.49] | 0.19 [0.13, 0.25] | 0.024 |

Re-run with the hosted embeddings endpoint on 25 Nov: the same numbers (keyword 0.270, hybrid 0.187, vector 0.111). Every mode is well above chance. **Hybrid does not beat keyword here**, so we do not claim it does. The corpus is synthetic and records of one cause read alike, which hurts a meaning-based search; relevance is "same cause set". These are pilot numbers on a rule-based relevance, not a human-judged result.

### Other measured checks (tests and fixtures, named)

| Check | Result | Source |
|---|---|---|
| Citation validator | catches 100 of 100 seeded defects, 0 false alarms in 100 clean reports | `tests/unit/test_validator_citations.py` |
| Refusal policy (rule-based classifier) | 30 of 30 on our own fixtures (15 refuse, 15 benign); injection quarantine 10 of 10; personal-data scrub 8 of 8. These fixtures were written by the code's authors, so they guard against regressions; the gold refusals are **not run yet** | `tools/run_guardrail_probes.py` |
| Corpus audit | 0 findings in 1,000 records (the first audit found every record inconsistent, so they were regenerated) | `python -m rca.corpus.audit` |
| Digest reducer | median 56.5 tokens, max 109, over 48 evidence samples | `tests/unit/test_digest.py` |
| Token guard | 1,000 random prompt sets never exceeded the 8,192 window; the character estimate undercounted JSON by 40 to 47 percent, so exact tokenizer counts are used | `tests/unit/test_guard.py`, `docs/review/ENDPOINT_CHECK.md` |
| Hosted embeddings | cosine 1.0000 against the local model | `docs/review/ENDPOINT_CHECK.md` |
| Tracing | one live Langfuse trace verified (23 Nov) | `tools/smoke_langfuse.py` |

## 5. What the demo shows today

A live shop, a detector that raises the incident about 10 to 15 minutes after a fault (by design), and a **rule-based** investigator that writes a validated, cited report with no model call, then a typed human approval and undo (S7, `docs/review/streams/s7.md`). Docker ran healthy on 23 Nov.

## 6. What is left, in order (the gate decides the order)

| Step | Why it comes here |
|---|---|
| Human review of flagged gold cards, tag `eval-frozen-v1` | week-1 gate: no baseline or agent counts before the freeze |
| Rule-based baseline held-out run; Single-prompt baseline with 3 prompting strategies on dev, the best on held-out; tag `baseline-recorded-v1` | the agent has to beat these |
| Agent loop: planner, labeler, critic, reporter on the existing tools, 10-step cap (fallback: planner-only agent) | the missing core |
| Live evaluations: reasoning judge calibrated on human grades, retrieval with hosted embeddings, reranker comparison, the single held-out run | fills layers 1 to 3 and the failure taxonomy |
| Server-side refusal check on follow-ups, then the 30 gold refusals once, untuned | the policy must hold when the API is called directly |
| 12-page report (10 of 12 pages filled today), demo recording, Langfuse screenshots with model calls, clean-machine test | deliverables |

## 7. Honest limits to state up front

- The week-1 gate was missed (the gold set was not frozen before code was written); it is recorded in `docs/deviations.md`, and no agent node exists, so the order is being restored.
- All data is synthetic from one generator; Rule-based baseline dev numbers have wide intervals (n = 20).
- The text-decisive family was renamed "weak-KPI, text-supported" because it did not meet its original definition.
- The detector delay, the 8B model's limits and what we do about them are in `README.md`, `docs/LIMITATIONS.md` and `docs/SMALL_MODEL.md`.
