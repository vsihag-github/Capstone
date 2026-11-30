# Evaluation report: the Autonomous RCA Investigator (this repository)

Written 30 Nov 2026. This report evaluates the investigator in this repository (called `submitted` in the harness) on three layers:
retrieval, reasoning and the final result. It also sorts the failures. All incidents are simulated, and part of the shop's catalog text
comes from public datasets (`THIRD_PARTY_NOTICES.md`). Every number comes from a file under `docs/review/results/`. Results that belong
to the other implementation of this project (`deepak-m1shra/agentic-ai-capstone`) are labelled as such. The investigator's held-out
results come from a single run, made once from a frozen configuration.

## 1. Summary

| Layer | Finding |
|---|---|
| Final result | On 60 unseen incidents the investigator passes 0.43 [0.32, 0.55]. The rule-based baseline (no model) passes 0.73 [0.62, 0.83] on the same incidents. The paired difference is −0.30 [−0.43, −0.17]: rules better, as the plan's decision rule is written. |
| Reasoning | Only 15% of the model's rankings had valid citations as written; the code's gate repaired or filtered the rest, so 98% reached a report. Once ranked, the top cause was right for 74% of single-cause incidents. |
| Retrieval | Given the failing stage, hybrid search finds a same-cause past incident in the top 3 for 92% of queries (chance 38%). The query the agent sends today carries no stage, and then retrieval is about at chance. |
| Failures | 34 of 60 failed. Pre-labelled by code: 28 reasoning errors, 6 unclassified, none in the retrieval, tool-call or hallucination classes. A person confirms the labels (section 7). |

It trails the baseline mainly on abstention: when the right answer is "inconclusive", it says so 40% of the time, against 85% for the
baseline. It also gives no usable split of the drop between two causes.

## 2. What was evaluated, and how

- System: the investigator of this repository: a 10-tool checklist, code-owned labels and re-test, Qwen3-8B (upGrad endpoint,
  8,192-token window) ranking the causes, a code gate (repair of mix-ups, citation and confidence validation), retrieval hints, a report.
  At most 10 model calls per incident; all 60 held-out incidents stayed within that budget.
- Set: `eval_b/`, 60 simulated incidents, fresh seed, frozen on 24 Nov (root hash `6f96f300…`). Families: single numeric (20),
  single text-supported (8), two-cause "compound" (12), evidence missing (8), cause outside the catalog (6), transient (6).
- Freeze and guard: configuration `docs/review/configs/submitted-frozen-v1.json` (hash `74c1b14a…`, tag `submitted-frozen-v1`;
  set tag `eval-b-frozen-v1`). The guard checked the set's manifest, the scoring-policy hash and the exact source tree (`26ba5afc…`),
  and wrote a lock so the run could happen once. A later merge of documents and tools during the run left the source tree identical to
  the frozen one (checked by hash). After the run, one file under `src/` changed: the read-only Streamlit viewer, `src/rca/ui/streamlit_app.py` (two fixes after a first live look). Every other file under `src/`, and the corpus, is identical to the frozen version; `git diff 6cfbfa7 HEAD --stat -- src` shows the single file. Lock and log: `data/eval/runs_b/heldout/submitted/` (`heldout-run.lock`, `run.log`).
- Scoring: `spec/scoring_policy.toml` (hash `70775bb9…` in the run's metrics). Each incident passes under its own rule. Intervals are
  95% bootstrap intervals. 60 incidents give wide intervals.
- Baselines: the rule-based baseline's `eval_b` run from the other line (0 model calls, same set and policy hash). It was produced by
  a different implementation's simulator, so this is a comparison on the same incidents, not on the same code path (section 8).
- Traces: each investigation of the held-out run is a Langfuse trace (tool, model and event spans with token counts); five public ones are listed in `docs/OBSERVABILITY.md`.
- Tuning: only on the 20 dev incidents, before the freeze: 5 of 20 passed at first, 6 after a crash fix, 10 after the ranking
  repair, the 10-call limit and the hosted embeddings (`docs/review/results/submitted_dev_v3_metrics.json`).

## 3. Layer 3: the final result (60 unseen incidents, one run)

Source: `submitted_eval_b_metrics.json`, `submitted_fresh_comparison.json`.

| Metric | Result |
|---|---|
| Pass rate | 0.43 [0.32, 0.55] (26 of 60) |
| Outcome accuracy | 0.68 [0.57, 0.80] |
| Abstention recall (right to say "can't tell") | 0.40 [0.19, 0.63] |
| Abstention precision | 0.57 [0.30, 0.83] |
| High-confidence wrong | 0.00 (it never claims High confidence; all 46 rankings were "Medium") |
| Calibration | Medium confidence was right 41% of the time (n = 46) |
| Detection rate / alert delay | 100% detected; median 15 minutes, 90th percentile 25.5 |
| Within the call budget | 100%; 0 errors |

False alarms are not here (every held-out incident has a fault). Tuning on 24 simulated fault-free 12-week runs gave a median of 15 alarms
across the 14 monitors (range 7 to 24; target 6 to 20; `docs/detector-tuning.md`); that is a simulation, and the five-minute provisional
signal's rate is unmeasured.

Pass rate by family:

| Family | Pass | n |
|---|---|---|
| Single numeric cause | 0.65 [0.45, 0.85] | 20 |
| Single text-supported | 0.38 [0.13, 0.75] | 8 |
| Two causes (compound) | 0.25 [0.00, 0.50] | 12 |
| Evidence missing | 0.00 | 8 |
| Cause outside the catalog | 0.17 [0.00, 0.50] | 6 |
| Transient dip | 1.00 | 6 |

Comparison with the rule-based baseline (paired, same 60 incidents):

| Comparison (investigator minus baseline) | Difference | 95% interval |
|---|---|---|
| Pass rate (primary) | −0.30 | [−0.43, −0.17] |
| Correct abstention (the 20 incidents where "inconclusive" is right) | −0.45 | [−0.65, −0.25] |
| Confident-wrong answers (60 incidents) | −0.13 | [−0.22, −0.05] |
| Pass rate, strict row (a model failure never counts as a pass) | −0.32 | [−0.45, −0.18] |

We fixed the decision rule before the run: "supported" if the lower bound of the pass-rate difference is above 0, "rules better" if the
upper bound is below 0, otherwise "not supported". The upper bound is −0.17, so the reading is "rules better". The lower confident-wrong
rate comes from the investigator never claiming High confidence, so it should not be read as better judgment. The strict row moves the
pass rate by only 0.02, so very few items failed because of the endpoint or the validator.

Where it loses: the two largest gaps are the incidents with no knowable cause (missing evidence 0 of 8, outside the catalog 1 of 6) and
the two-cause incidents. When evidence is missing or the cause is outside the catalog, the model still proposes causes and they pass the
gate. The share error on the two-cause incidents is 0.5, because the investigator produces no usable split of the drop between two causes.

## 4. Layer 2: reasoning

Source: `submitted_reasoning_eval_b.json`. Computed by code from the run (no model judge: in the other line the model judge failed its
calibration, so it is not used for any claim here).

| Measure | Result |
|---|---|
| Incidents where a ranking was attempted | 47 of 60 |
| Citations valid exactly as the model wrote them | 7 of 47 = 15% [6%, 26%] |
| Rankings needing the code's repair of a mix-up | 23 of 47 = 49% [34%, 64%] |
| Remaining rankings (valid after the code dropped unsupported candidates; inferred from the event log) | 17 of 47 |
| Rejected by the gate in the end | 1 of 47 = 2% |
| Reached a report | 46 of 47 = 98% |
| Top-1 cause right, single-cause incidents answered with a cause list | 25 of 34 = 74% [59%, 88%] |
| Both causes in the top 3, two-cause incidents | 3 of 11 = 27% [0%, 55%] |
| Decisive-evidence labelling | not comparable (this repository's evidence ids do not match the truth's ids) |

A ranking that reaches a report has passed the gate, so every citation in a report resolves to evidence the code labelled for that cause;
no invented signal id gets through. The 15% shows what the gate is for: left to itself the small model almost never cites correctly. A
person's rating of a sample of reports (are the claims faithful to the evidence?) is not done: the explanation texts are not kept by
the harness run.

## 5. Layer 1: retrieval

Source: `submitted_retrieval_eval.json`; tool `tools/eval_retrieval.py`. Leave-one-out on the 360 scripted incident records that name a
cause: each record is a query; the record itself and newer records are invisible; a result is relevant if it shares a cause. Local and
hosted embeddings gave identical vectors (cosine 1.0 on a check), so the local one was used. Random-pick baseline: hit@3 0.38, hit@5 0.54,
precision 0.15, MRR 0.29.

| Query | Mode | hit@3 | hit@5 | precision@3 | MRR |
|---|---|---|---|---|---|
| With the failing stage (the design's query) | keyword | 0.73 [0.68, 0.77] | 0.80 | 0.43 | 0.62 |
| | vector | 0.89 [0.86, 0.92] | 0.92 | 0.67 | 0.79 |
| | hybrid | 0.92 [0.89, 0.94] | 0.96 | 0.63 | 0.78 |
| The agent's query today (no stage) | keyword | 0.32 [0.28, 0.37] | 0.49 | 0.15 | 0.25 |
| | vector | 0.46 [0.41, 0.52] | 0.56 | 0.21 | 0.32 |
| | hybrid | 0.42 [0.37, 0.47] | 0.64 | 0.16 | 0.30 |

Vector and hybrid are clearly better than keyword, and about equal to each other. As the agent uses retrieval today, it is no better
than a random pick, because its query carries no stage. Retrieval is on no decision path (hints only), so it cannot change the pass
rate; the first improvement to make is to pass the confirmed stage into the query. The corpus is scripted, so these numbers describe
this corpus, and the stage correlates with the cause in how the records were generated; real incidents would score lower. The
corpus has 473 documents, below the minimum of 500.

## 6. Prompt and window use

The model was probed on 28 Nov: 8,000 tokens in succeeded, 8,300 was rejected; output above 1,024 is rejected by the gateway. On the
20 dev calls the prompt averaged about 3,570 tokens (largest per-item average 3,620), well under the 6,000 cap and the 8,192 window. The
design does not run into the window; whether a larger window would help was not tested.

## 7. Failure taxonomy

Source: `submitted_taxonomy_eval_b.json`. Each failed incident is pre-labelled by code from its trace and no person has reviewed the labels yet. Read the class counts as a first sort made by code, not as a verified diagnosis of each failure.

| Class (roll-up of F1 to F7) | Pre-labelled |
|---|---|
| Reasoning error (wrong ranking or attribution, misread evidence) | 28 |
| Retrieval miss | 0 |
| Tool-call error (wrong tool, invalid output, budget) | 0 |
| Hallucination (unsupported claim) | 0 |
| Unclassified (the trace shows no cause) | 6 |
| Failed incidents | 34 of 60 |

A few of the zeros need explaining. Retrieval miss cannot fire, because retrieval is on no decision path and the trace cites no
documents; retrieval is judged in section 5. Hallucination is read from claims in the trace, and the gate removes unsupported claims
before a report is written, so the raw rate is the 85% of rankings that needed repair or filtering (section 4). Tool-call error is a
real zero: no run errors, no budget overruns, and the fixed checklist always includes the critical tools. The 28 reasoning errors are, by the
classifier's rules, answers where the ranking was wrong, where the right answer was "inconclusive" and the system named causes, or where
the share split was off.

## 8. Limitations

- One run, 60 incidents: the intervals are wide; a difference smaller than about 0.15 in pass rate cannot be told from noise.
- The baseline's rows come from another implementation's simulator. The two implementations' worlds differ in details. The planned
  check (run the rule-based system on dev here and compare) is not done, so the comparison is on identical incidents but not proven
  identical in how each world was built.
- Scoring policy: some lenient routes named in it apply to the first gold set only; on this set the evidence-missing incidents need an
  exact "inconclusive" for both systems.
- Corpus: 473 scripted documents; no hand-written records; AI-assisted drafting (`corpus/PROVENANCE.md`).
- Not built or not measured: a refusal policy, personal-data handling, a test of the real model against prompt injection; label correctness; a human rating of
  report faithfulness; a window-sensitivity or larger-model comparison.
- The investigator takes one snapshot at alert time in the harness; two dev incidents stopped at "not yet confirmable" where the live
  system would re-check later.
- Guardrails: five offline tests (`tests/unit/test_injection_guardrails.py`) use a scripted model that obeys an instruction planted in a tool result, and check that the code removes or rejects it. They test the checking code, not Qwen, so they cannot show that the real model resists injection, and the checks do not stop a wrong order among causes that all have real support.
- Confidence is always Medium: the High gate is strict, so the confident-wrong rate says little about calibration.

## 9. What would improve the result (not done; the system is frozen)

1. Pass the confirmed stage into the retrieval query (section 5).
2. Abstain when the evidence is missing or the cause is outside the catalog (the largest gap).
3. Produce a share split for two-cause incidents, or abstain from naming shares.
4. Re-check "not yet confirmable" incidents later, as the live system does.
5. Add the missing guardrail tests and the 50 hand-written corpus records.
