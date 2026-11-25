# Review of the final report, as the strictest grader would read it (26 Nov 2026)

Status: written on 26 Nov 2026 on branch `stream/report-opus`, from `docs/report/REPORT.md` and its PDF at commit `4f289f1`, against the Track B template's criteria
(as listed in `docs/report/OUTLINE.md` and `docs/TRACEABILITY.md`), the mentor's two concerns, and every committed result file in `docs/review/results/`. No endpoint was called;
`eval/truth/`, held-out gold items and `.env` were not read. All data in the project is synthetic. The improved report (12 pages) is on this branch; the changes are listed in section 3.

## 1. Scorecard (out of 10)

"Before" is the report as received; "after" is the version on this branch. The two scores differ only where the text could fix something; missing evidence stays missing.

| Criterion | Before | After | One-line reason |
|---|---:|---:|---|
| Task decomposition (spec, refusals, correct answer, gold set) | 8 | 8 | clear spec and gold set; the same-stage scoring sentence was wrong ("scored on abstention only"; the policy scores the cause list), now fixed; the missed gate is stated |
| System design | 6 | 8 | the system-context figure was unreadable (a tall graph at about 6-point text using most of a page); replaced with a one-glance "who decides what" diagram that also shows the loop |
| Prompting baseline, three strategies, how the model breaks | 8 | 9 | strong measured evidence; now a five-point "how it breaks" list that answers mentor concern 2 directly |
| RAG (chunking, hybrid, reranker, citations, recall apart from answers) | 7 | 7 | honest and measured; weak by result (retrieval changes no verdict); the strict-vs-lenient success@5 needs explaining and now has plain definitions |
| Agent layer | 7 | 7 | sound guards and a worked example; the loop diagram removed in favour of the overview, the node table kept |
| Evaluation, three layers, failure taxonomy | 6 | 7 | layer 3 is exemplary (pre-declared claims, paired tests); layer 2 has no validated number; taxonomy counts not produced. Added three checks on our own scoring (strict rule, calibration, repeatability) |
| **Section 7, compensating for a small model (graded)** | 7 | 8 | good mechanism table; now opens with the measured weaknesses, marks unmeasured rows, names the evidence file per row, and lists what was tried and did not work |
| Responsible AI | 6 | 6 | human boundary is strong; refusal 6 of 15 on the frozen items and no live injection runs; added the design finding that the model path cannot decline |
| Shipping and observability | 6 | 8 | Docker verified once, Langfuse real traces; the latency sentence quoted the wrong run (172 s is run 1; the Full agent's run 2 is 26 s), now fixed; the report said "the GitHub CI run was not done" although CI ran on every push; corrected, and a clean-machine test now passed (section 4) |
| Limits and design choices | 9 | 9 | unusually candid defect table; alternatives listed; added "what we would do next" |
| Writing, layout, figures | 6 | 8 | literal `**` on page 5, a half-empty page 5, three dark screenshots over 1.5 pages; now one diagram, two screenshots, plain-language definitions on page 2 |
| Mentor's two concerns answered | 8 | 9 | both answered with numbers on page 2, including the limit of our own audit |

## 2. Red flags and misalignments (quoted, with the fix)

| # | Severity | Where | What a grader reads | Fix |
|---|---|---|---|---|
| 1 | high | `README.md`, the first thing a grader opens | "Status: as of 24 Nov ... **The language-model agent loop is not built, no live evaluation has been run** ... the tag `eval-frozen-v1` does not exist", "Results pending: no evaluation run exists yet", "Single-prompt baseline, Agent without retrieval and Full agent are **not run yet**" | **fixed**: README leads with the held-out table, one-paragraph result, and three commands to run it; stale rows corrected; the AUTO block (which always says "pending" on a fresh clone, because run folders are not in git) is moved below and explained |
| 2 | high | report section 9 | "on dev it took about 20 s per incident, and the shared endpoint was slower on held-out (mean 172 s)": 172 s is run 1 (`agent_run1_heldout_rescored.json`); the Full agent of the table is run 2, 26 s (`agent_run2_heldout_rescored.json`) | **fixed**: "the Full agent takes 26 s ... (the first, retrieval-less run averaged 172 s because the shared endpoint was slow)" |
| 3 | high | report sections 6 and 1 | the family table shows the rules at 0.75 on text-supported items, yet the text says "The rule-based baseline cannot read text, so it fails the 8 text-supported items 'by construction'". Contradiction, and it hides that the scoring policy lifted the rules from 0.00 to 0.75 on those items | **fixed**: a paragraph shows the pass rates under the stricter original rule (rules 0.67, prompt 0.52, agent 0.72, from each file's `policy` block) and says the policy, set before any held-out run, favours the rules |
| 4 | high | report section 1 | "Two causes at the same funnel stage ... are scored on abstention only": wrong. Under the policy, same-stage pairs are scored on both causes in the top three; only the share is not scored (`docs/EVAL_METRICS.md` section 4) | **fixed** |
| 5 | medium | report figure "System context" | unreadable at print size (about a page for a figure with 6-point text); page 5 half empty because the loop figure did not fit | **fixed**: new `docs/assets/diagrams/04-report-overview.svg` |
| 6 | medium | report page 5 | literal asterisks: "\*\*Measured, 36 dev-anchored queries, 95% intervals (`retrieval_ablation_dev.json`; ...)\*\*" (the converter cannot bold across a code span) | **fixed** |
| 7 | medium | report summary | measures used without definition ("abstention recall", "high-confidence wrong", "McNemar", "kappa", "MRR", "success@5", "Shapley", "reciprocal rank", "CUSUM") | **fixed**: a "How to read the numbers" paragraph on page 2 and a plain definition at first use of each |
| 8 | medium | report section 6, calibration | not reported: the files show accuracy at High below accuracy at Medium (rules 0.72 at High against 1.00 at Medium; agent 0.81 against 1.00). A grader who finds it in the JSON reads "High" as overclaiming | **fixed**: stated, with the conclusion that the rubric orders evidence but is not calibrated |
| 9 | medium | report section 8 | "the 15-of-15 target is not shown" implies a model run could show it. In the code the follow-up model output (`FollowAnswerOut`) has no decline field, so only the code rules can refuse: running the items through the model cannot raise 6 of 15 | **fixed**: stated as a design limit; the target is "not met" |
| 10 | medium | `docs/EVAL_METRICS.md` line 197, `docs/MENTOR_FEEDBACK_RESPONSE.md` section 2 | "held-out abstention recall 0.85" for the rule-based system: superseded by the re-score (0.80, `rules_heldout_rescored.json`) | **needs a team edit** (files outside this stream; section 5) |
| 11 | medium | `docs/EVAL_METRICS.md` section 1 and 1b | the summary tables still say layer 3 "**Rule-based baseline on dev only**; ... held-out **pending**" and "Failure taxonomy ... empty until runs exist"; dimension 1 "pending until a run exists" (detection 58 of 60 is measured) | **needs a team edit** (section 5) |
| 12 | medium | `docs/LIMITATIONS.md` | header "the held-out run has not happened"; L13 "the tag `eval-frozen-v1` does not exist yet"; L17 "The agent loop is not built"; L18 "No live evaluation numbers"; L21 "A real Langfuse trace ... does not exist yet" | **needs a team edit**; the report cites this file for its limits |
| 13 | low | `docs/TRACEABILITY.md` (the grader's map) | "dashboard screenshots ... still to be taken", "12-page report ... PDF pending", "held-out run 2 ... in progress; H2 undecided", judge "pending" | **fixed** |
| 14 | low | report and docs | "frozen before agent code" vs "some foundation code predates the freeze": correct in the report, but `docs/DEMO_SCRIPT.md` said "the gold set was reviewed and frozen before any agent code" | **fixed** in DEMO_SCRIPT |
| 15 | low | report section 7 | "digest ... a line of at most 80 tokens" while the measured maximum is 109 (`funnel_compare` is allowed 110) | **fixed**: "about 80 tokens (110 for the funnel comparison)" |
| 17 | high | report sections 9 and 10, README, TRACEABILITY, LIMITATIONS L19 | "the clean-machine install test and the GitHub CI run were not done": CI has run on every push and passed on the base commit (run 143). Underclaiming a working deployment costs marks in the 20% "working system" weight | **fixed** in the report, README and TRACEABILITY; LIMITATIONS L19 needs a team edit |
| 16 | low | report summary | the H1 headline mixes "accuracy" and "pass rate"; "Two items is not much" (section 5) reads as apologetic | reworded |

**Claims stronger than evidence: none found in the numbers.** Every figure in the report was checked against its JSON (pass rates, intervals, paired differences, p-values, calibration, family rates, judge kappas, refusal counts, tokens, tool calls, wall times). The risks were the three
wordings above (2, 3, 4), not the numbers.

**What would rank this above 39 other groups.** Top reports (a) put the answer and its evidence on page 1, (b) make one design argument that every section supports, (c) treat negative results as findings with a mechanism, (d) show the grader how to verify a number in one command, and (e) look finished.
This report now does (a) to (c): page 1 states the result and the lesson, section 7 is organised as weakness, mechanism, measured effect, and "what did not work". The rigour is already rarer than most capstones (pre-declared hypotheses, paired tests, a defects table). What it still lacks is
(d) partly (the README now gives the run commands) and the two runs that turn the weakest layer into evidence: confirmed taxonomy counts and a judge checked against a person (section 4, items 1 and 2). An "agent v2 on a fresh set" result, if `stream/agent-v2` produces one honestly, would answer the obvious question "could the model add accuracy?"; two HTML-comment slots mark where it goes (summary and end of section 6), and the rest of the text stands without it.

## 3. What changed on this branch

- `docs/report/REPORT.md` and `docs/report/REPORT.pdf` (12 pages, built with `tools/build_report.py`): new page 1 (question, answer, table, how to read the numbers, four findings, what is not shown, mentor concerns); overview diagram; "how the small model breaks" list; plain definitions;
  corrected latency, same-stage scoring and digest size; three checks on our own scoring (strict rule, calibration, repeatability); section 7 restructured; refusal design limit; two agent-v2 slots (HTML comments, invisible in the PDF); "what we would do next". No number was changed or invented.
- `docs/assets/diagrams/04-report-overview.svg` (new); `tests/unit/test_report_charts.py` now expects the new figure set (two screenshots, the overview diagram).
- `README.md`, `docs/TRACEABILITY.md`, `docs/DEMO_SCRIPT.md`: brought to the final state (section 2, items 1, 13, 14).
- New offline tools, tested with synthetic rows and the scripted fake model (`tests/unit/test_gap_tools.py`, 4 tests): `tools/taxonomy_counts.py` (failure-taxonomy pre-labels and the four-class roll-up for stored held-out runs, no model call) and
  `tools/run_refusal_items.py` (the 30 frozen refusal items through the agent's follow-up path, counts and item ids only).
- Checks: `tools/check_docs.py` 0 errors; `tests/unit/test_build_report.py`, `test_report_charts.py`, `test_render_docs.py`, `test_gap_tools.py`, `test_check_docs.py` pass; ruff clean. The headline-number test still passes against the result files.

## 4. Gaps: what is not run, its value, and what to run tonight

Value is the expected gain in the score for a strict grader (H high, M medium, L low). "Mac" means the team's machine with the run folders in `data/eval/runs/` (and, where marked, the upGrad key, one request at a time).

| # | Gap | Value | By tomorrow? | Who, where | Exact command | Risk |
|---|---|---|---|---|---|---|
| 1 | **Failure-taxonomy counts for the held-out failures** (the template names the taxonomy) | H | yes, about 1 min plus 30 to 45 min for a person to confirm the labels | Mac, **no key** | `uv run python tools/taxonomy_counts.py rules=data/eval/runs/heldout/rules/heldout-run-2 prompt=data/eval/runs/heldout/prompt/heldout-run-1 agent-no-rag=data/eval/runs/heldout/agent-no-rag/heldout-run-1 agent=data/eval/runs/heldout/agent/heldout-run-2` -> `docs/review/results/taxonomy_heldout.json` | low. The agent's trace has no labeler, claim or retrieved fields, so most labels will be F1, F3 or F6 and some "unclassified"; report that honestly. A person confirms each label |
| 2 | **Judge checked against a person** (today's labels were written by a model) | H | yes, 60 to 90 min of a person's time | Mac, **no key** (the judge's answers are already in `judged.jsonl`) | a person fills `rater_a.csv` in the review pack from `docs/review/results/judge_sheet_dev_unlabelled.csv`, then `uv run python tools/judge_run.py score --pack data/eval/review --out docs/review/results/judge_calibration_dev_human.json` | low: the judge may still fail the gate, which is still a valid result and removes the "model-written labels" caveat. Do not tune the judge prompt afterwards |
| 3 | GitHub CI run | M | **already done; the report was wrong.** CI has run on every push (run 143 on the report's base commit `4f289f1`: success); this branch's push started run 151 | automatic | the fork's Actions tab | none; the report now says so |
| 4 | Clean-machine install test | M | **done here on 26 Nov** (Linux, no Docker): fresh clone, lock-file install, ruff clean, spec-check 18 of 18, corpus audit, 1,684 unit tests passed, 17 skipped; a Mac run with Docker would add the image build | cloud (done) / Mac with Docker | `bash tools/clean_machine_test.sh stream/report-opus` | low |
| 5 | Refusal items through the model | L to M | yes, about 50 model calls, 10 to 15 min of key time | Mac, **key**; live path running with CL-01 investigated (`tools/demo_prewarm.py`) | `uv run --env-file .env python tools/run_refusal_items.py --investigation <CL-01 investigation id>` -> `docs/review/results/refusal_items_model.json` | low; it **cannot raise 6 of 15** (the model path has no decline), it shows false refusals with the model and whether the 9 missed items get an answer or an abstention |
| 6 | Determinism check | L | possible but costly: two uncached dev runs of the agent (about 20 items x about 6 calls each, twice) | Mac, key | `RCA_LLM_CACHE_MODE=off RCA_AGENT_CONFIG=docs/review/configs/dev-final-v1.json uv run rca eval-run --split dev --system agent` twice into two folders, then compare item rows (as `tools/paired_compare.py` does) | medium: 2 to 3 hours of shared key time for a result the report already partly has (run 1 equals the no-retrieval run item for item). **Not worth it tonight** |
| 7 | Follow-up questions through the model (30 items) | M | no: each item needs an agent investigation of its gold incident as context; no runner exists | would need a new runner (cloud) and about 30 agent investigations (key) | none | high for tonight; **skip**, keep it listed as not run |
| 8 | Paired live injection and personal-data runs | M | no: the paired runs need the held-out host worlds (GH-05 to GH-11), a second held-out-world run, and a runner that does not exist | | none | high (held-out discipline); **skip** |
| 9 | Planner and labeler micro-evaluations, context ladder | M | no: the 50 planner snapshots and 100 labeler items were never built | | none | **skip** |
| 10 | Hybrid success@5 under the lenient reading | L | yes, offline | Mac (needs the BGE model) | add a lenient relevance flag to `rag/eval_v2` (not built) | not worth building tonight |
| 11 | Hand-written corpus records; an audit independent of the generator | M for concern 1 | no: new records change the corpus build and hashes | | none | **skip**; the report states both limits |

**Run first tonight, in this order:** (1) taxonomy counts, then a person confirms the labels (no key); (2) a person labels the judge sheet and `judge_run.py score` (no key); (3) `docker compose up --build` once more on the Mac after merging, to pair the clean-machine result with the image build; (4) only if key time remains, the refusal items through the model.
Then put the results into the report: one row in section 6 ("Failure taxonomy", replacing "not produced") and the judge table (labels by a person). Both fit in the current page budget if the "Three checks" paragraph is shortened by two lines; rebuild and confirm 12 pages.
**Not worth the risk tonight:** determinism (key time), follow-ups, injection and personal-data runs, planner and labeler evaluations, new corpus records: each needs new runners or touches held-out worlds hours before submission.

## 5. Edits needed in files this stream may not touch

- `docs/EVAL_METRICS.md`: line 197 "held-out abstention recall 0.85" -> 0.80 (re-scored); section 1 table rows for layer 3 and the taxonomy ("pending") -> measured, with the held-out files; section 1b dimension 1 ("pending until a run exists") -> detection 58 of 60 measured; dimension 6 ("the rest pending") -> held-out figures; the "Agent (tuned)" column is run 1 (6,999 tokens), say so beside the run-2 Full agent (7,312).
- `docs/MENTOR_FEEDBACK_RESPONSE.md` section 2: "held-out abstention recall of 0.85" -> 0.80; section 4 heading "Not finished (as of 25 Nov)" -> add Docker and report state of 26 Nov.
- `docs/LIMITATIONS.md`: header, L13, L17, L18, L21 are stale (section 2, item 12); add the calibration finding (High is not more accurate than Medium) and the refusal design limit (the model path cannot decline).
- `docs/deviations.md`: add a 26 Nov line: "report figures changed (overview diagram replaces the system-context and loop figures; one Langfuse screenshot dropped) to keep 12 pages readable; no number changed".
