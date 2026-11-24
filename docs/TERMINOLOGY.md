# Terminology: project words, the standard words they stand for, and what we decided

Status: written on 24 Nov 2026 after a review of non-standard names in the project. Section 1 records a rename that was **done** across the code, tests, tools and documents; sections 2 to 4 list the other project-specific words, what each really means, the standard term, and whether it was renamed or kept (with the reason). If a word in this project is unclear, look here first, then in [GLOSSARY.md](GLOSSARY.md).

## 1. The four systems: renamed

The evaluation compares four systems. They used to be called SYS-R, SYS-P, SYS-A0 and SYS-A, which says nothing to a newcomer. They are now named for what they are, using the template's own wording where it has one.

| Old label | New name | Code id (CLI `--system`, run folders, metrics files) | What it is |
|---|---|---|---|
| SYS-R | **Rule-based baseline** | `rules` | the fixed checklist of tools plus the verdict engine; no model call |
| SYS-P | **Single-prompt baseline** | `prompt` | one prompt over a summary of all evidence (the template's "single-prompt baseline"); three prompting strategies |
| SYS-A0 | **Agent without retrieval** | `agent-no-rag` | the agent with document search switched off (an ablation) |
| SYS-A | **Full agent** | `agent` | planner, labeler, critic and reporter around the code nodes |

What changed in the repository: Python modules (`rca.agent.sys_r` is now `rca.agent.rule_baseline`, `rca.harness.systems.sys_r` is now `rca.harness.systems.rules`), the result class (`SysRResult` is now `RuleBaselineResult`), the system registry in `rca.harness.run`, the `rca eval-run --system` values, run folder names (`data/eval/runs/<split>/rules/`), test files (`test_rule_baseline_unit.py`, `test_rule_baseline_scripted.py`), the saved dev-run artifacts (`docs/review/s6/rules_dev_final_gold/`, and the earlier run before the gold fixes in `rules_dev_before_goldfix/`), and every document. The frozen gold files in `eval/` never contained the old labels, so the freeze hash did not change. Anything dated before 24 Nov that says SYS-R, SYS-P, SYS-A0 or SYS-A (for example in a git commit message) refers to the systems above.

## 2. Evaluation words

| Project word | What it means | Standard term | Decision |
|---|---|---|---|
| gold set, golden data | the frozen test items with known answers | gold standard / ground-truth test set | kept (standard) |
| dev, held-out | tuning incidents and the run-once incidents | development set and held-out test set | kept (standard) |
| frozen, freeze tag `eval-frozen-v1` | the set is hashed and tagged so it cannot change | dataset freeze / versioned test set | kept; the tag name is defined once in the README |
| sealed truth | the record of the injected fault, hidden from the system | ground truth, kept sealed | kept as "sealed truth"; read it as ground truth |
| counterfactual truth, Shapley share | each cause's true share of the loss, from running the simulator with causes alone and together | counterfactual attribution | kept (standard) |
| pass rule | how one item is scored (outcome class, top-1, or both causes in the top 3) | scoring rule | kept; defined in EVAL_METRICS.md |
| week-1 gate | evaluation set frozen and baselines recorded before agent code | the template's "Week 1 gate" | kept (it is the template's own name) |
| families: single, compound, outside, transient, missing, text_decisive | incident types in the gold set | incident categories: single-cause, multi-cause, out-of-catalogue, transient, evidence-missing, weak-KPI text-supported | prose uses the plain names; the code identifiers stay (`compound`, `text_decisive` ...) because they appear in frozen files; `text_decisive` was renamed in prose on 23 Nov because it did not match its original definition |
| abstention | answering "inconclusive" or "no confirmed drop" instead of naming a cause | abstention / selective prediction | kept (standard) |
| high-confidence-wrong rate | share of items answered at High confidence that fail | confident error rate | kept; defined in EVAL_METRICS.md |
| Layer 1, 2, 3 | retrieval, reasoning, final result | evaluation levels | kept; the template asks for these layers |

## 3. System and design words

| Project word | What it means | Standard term | Decision |
|---|---|---|---|
| world | the simulated shop and its shoppers | simulated environment | kept in code; prose says "simulated shop" first |
| investigator | the program that diagnoses an incident | RCA agent / assistant | kept |
| verdict engine | the rules that label evidence, rank causes and set confidence | rule-based decision engine | kept; defined once in the README |
| digest, digest reducer | a short summary of a tool result that keeps every quotable number | evidence summary / context compression | kept in code (`digest.py`); documents say "evidence summary (digest)" on first use |
| trigger bucket | the five-minute interval in which the detector first alarmed | alert window | kept; defined in the glossary |
| re-test | a fresh check that the drop is real before investigating | confirmation check | kept |
| ablation | removing or swapping one part to measure its effect | ablation study | kept (standard); the list is in PROJECT_GUIDE.md part 11 |
| compensation mechanisms M1 to M16 | the things we did for the small model | small-model mitigations | kept; the template calls the section "compensate for a small model" |
| tool context, checklist | code objects for the tool run and the fixed list of tool calls | n/a | kept internal |

## 4. Identifier schemes (the letter-number labels)

These labels are project-internal and several clashed. They are not renamed in the files that use them (that would break links and tests), but each scheme is now documented, and the clash I introduced is fixed.

| Scheme | Means | Where | Note |
|---|---|---|---|
| CL-01 to CL-13 | the 13 scripted incidents (CL = from the original **c**hecklist) | `spec/incidents/checklist.toml`, many tests | kept; renaming would touch 18 test files and the spec |
| GD-nn, GH-nn | generated dev and held-out incidents | `eval/gold/incidents.jsonl` | kept (frozen) |
| FU-nn, RF-nn, BN-nn, RQ-nn | follow-up, refusal, benign control, retrieval query | `eval/gold/*` | kept (frozen) |
| T1 to T44 | build tasks | `docs/review/TASKS.md` | kept |
| S1 to S7, D1 to D3 | build streams and documentation streams | `docs/review/streams/` | kept as history; D1 to D3 are not the same as decisions D1 to D12 |
| A, B, D, E, F with a number | design decisions by area (A8, D2, E4 ...) | `docs/DESIGN_DECISIONS.md` | kept |
| M1 to M16 | small-model mechanisms | `docs/SMALL_MODEL.md` | kept |
| J1 to J5 | rubric items for the judge | `docs/EVAL_METRICS.md` | kept |
| F1 to F7, F2c | failure classes | `src/rca/harness/taxonomy.py` | kept |
| L1 to L33 | limitations | `docs/LIMITATIONS.md` | kept |
| P1 to P10 | pending items for 24 Nov | `docs/review/TASKS.md` | kept |
| W1 to W17 | remaining work with estimates (was R1 to R17, which clashed with the critique rules R1 to R6 and the risks R1 to R6) | `docs/review/TASKS.md` | renamed on 24 Nov |

## 5. Words we would still change if the mentor prefers

- "digest": "evidence summary" is clearer; a rename touches about 15 modules and tests.
- "verdict engine": "decision engine" is common; "verdict" is the word the programme's design pack used.
- "world" in code: "environment" is the reinforcement-learning term.
