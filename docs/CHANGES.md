# Change log of the evaluation and submission branch

What was changed on top of the original `main` of this repository (commit `8ab71ef`, the teammate's "Adding Eval Report", on top of `ea8f786`, "Technical Report"), when, and why. One entry per
change. The longer reasoning, with the numbers, is in [deviations.md](deviations.md); this file is the index. Rule for keeping it
current: **every commit that changes behaviour, a result or a deliverable adds an entry here in the same commit.** Status words:
*tested* means an offline test covers it; *run* means it has been run against the live endpoints with the result recorded.

All shop data is synthetic. Results of the other line (`deepak-m1shra/agentic-ai-capstone`) that appear in the evaluation files are
labelled as such wherever they are used.

## Why this branch exists

The first submission pointed at this repository as it stood on `main`: a working investigator (checklist, re-test, Qwen ranking with
validation, historical hints) with no evaluation, no tracing dashboard and no Docker image. The brief asks for all three, so they were
added here with the smallest changes that make them real, and the investigator itself was changed only where a defect or a Track B
limit required it (each such change is listed below with its reason).

## Entries

| # | Date | Commit | Change | Why | Status |
|---|---|---|---|---|---|
| 1 | 28 Nov | `1ce3c5c` | Gap audit, `docs/review/GAPS.md` | Before adding anything, list what the brief requires that this line lacked (no evaluation, Langfuse, Docker; step limit; corpus size; guardrails) | reference |
| 2 | 28 Nov | `3dd389a` | Langfuse tracing: one trace per investigation with a span per tool call and per model call (`src/rca/obs`, hooks in the gateway, the tools, the agent store and queue) | The brief asks for a trace dashboard with real executions. Prompt text is off by default and enabled with `RCA_TRACE_CONTENT=1`; keys are never recorded | tested; *run* for three demo traces, public URL recorded |
| 3 | 28 Nov | `fa1a1d9` | Docker image and compose file for the shop and the investigator (`Dockerfile`, `docker-compose.yml`, `docker/init.sh`, `docs/DEPLOYMENT.md`) | The brief asks for a working container deployment; read-only root, dropped capabilities, ports bound to 127.0.0.1, no secret baked in | tested (static); *run* on the Mac, see 7 |
| 4 | 28 Nov | `72cc654` | Imported the frozen gold sets (`eval/` 80 incidents, `eval_b/` 60), the scoring policy, the harness and the other line's labelled results | An evaluation needs a gold set frozen before the system is measured; building a new one would have restarted the freeze. Roots verified: `b942c929…` and `6f96f300…` | tested; verified |
| 5 | 28 Nov | `62aebe5` | Harness wrapper for this line's investigator (`harness/systems/submitted.py`) and the pre-registered plan `docs/review/EVAL_PLAN_THEIRS.md` | Measure this line's own agent, with the decision rule written before any run | tested |
| 6 | 28 Nov | `caad986` | One-page map of the five deliverables, `docs/README_DELIVERABLES.md` | Show where each deliverable comes from and what has not been run | reference |
| 7 | 28 Nov | `ea3eeba`, `3e448ae` | Docker image installs the package editable | The first container run failed: the code looks for `spec/` and `corpus/` next to its source tree, and a regular install moved the package into `site-packages` ("shop.toml: the file is missing"). The fix is one flag | *run*: shop healthy, investigator started |
| 8 | 28 Nov | `2401a55` | The adapter records why a ranking was rejected (review reason, validation errors, proposed causes) | The first dev run showed items ending "inconclusive" with no visible reason. Diagnostic only; no effect on an outcome | tested |
| 9 | 28 Nov | `669c627` | Bug fix in `agent/runner.py`: publish the validated attempt's ranking | After a filtered first model attempt, a clean retry wrote no filter event and the first attempt's filtered copy was published, which failed an order check ("persisted ranking no longer passes validation"). It crashed 2 of 20 dev items. Reproduced offline first | tested (`test_stale_filtered_ranking.py`); dev: 0 errors after |
| 10 | 28 Nov | `368f8ab` | Independent review, `docs/review/CRITIC_SUBMISSION.md` | A reader who had not followed the work looked for gaps against the brief and for weaknesses in the evaluation | reference |
| 11 | 28 Nov | `efbd89c` | Model-call limit 12 → 10; a run without the corpus index is refused; taxonomy fields and a `model_failure` flag in the trace; the frozen config pins the code tree, corpus files, budget and eval set and the held-out guard re-checks them; `submitted` cannot run on the first held-out set; the paired test checks both runs used the same scoring policy and adds a strict row and a "rules better" reading | Review findings: the Track B limit is 10 agent steps; a run could silently skip retrieval; "frozen" did not freeze the code; a dead endpoint would have scored as a correct abstention on the items whose gold answer is "inconclusive"; the comparison trusted rows scored elsewhere | tested |
| 12 | 28 Nov | `d0ee587`, `0efa546` | Citation repair in `agent/model_ranker.py`: keep only the supports that code labelled `supports` for that cause, set the contradictions from the labels; invented ids, unknown causes and abstentions are never repaired and still fail the ranking | The dev run showed Qwen3-8B citing real signals that belong to other causes; their validator rejected 5 of 20 rankings twice. The model still chooses the causes, their order, the confidence and the wording; nothing code did not label can reach a report; every repair is logged. Reverses their earlier "never repair" rule for mix-ups only | tested; dev result recorded below once run |
| 13 | 28 Nov | `d0ee587` | Corpus stays at 473 documents (minimum 500) | The plan counts 523 (23 reference, 450 scripted, 50 hand-written); the hand-written 50 were never supplied. Regenerating would reshuffle every scripted record the day before a mentor session | stated as a limitation |
| 14 | 28 Nov | `f5b0154` | Read-only Streamlit front end (`src/rca/ui/streamlit_app.py`) and a third compose service | Track B asks for a Streamlit front end; the console here is FastAPI/htmx. Approvals, review and retry stay in the console | tested with Streamlit's own test harness |
| 15 | 29 Nov | `0efa546` | Corpus index built and queried with the upGrad embeddings endpoint (`RemoteEncoder`, `RCA_EMBEDDER`), local model as fallback | upGrad's mail of 13 Nov provides the endpoint "required for RAG" in Track B; this line embedded locally with the same model | tested offline; *run* pending |
| 16 | 29 Nov | `cc630aa` | `tools/check_endpoints.py`: one tiny chat call and one embeddings call with this line's own settings, plus a hosted-versus-local vector comparison | This line had no endpoint check; the other line's `smoke_endpoints.py` does not exist here and depends on code this line lacks. Prints no key | tested without keys (reports what is missing); *run* pending |
| 17 | 29 Nov | `c372b2d` | README rewritten; new whole-project guide `docs/PROJECT_GUIDE.md`; `DEPLOYMENT.md` and `README_DELIVERABLES.md` brought up to date | The README lacked the overview, the status, Docker and Streamlit instructions, the embeddings and evaluation sections and a repository map; two docs still said Docker had not been run, that there was no Streamlit service and named an old branch | docs only |
| 18 | 29 Nov | `f21b314` | `docs/PROJECT_GUIDE.md` gets a plain-language section 0 (the exam analogy, baselines, grading, the commands in plain words, an invented worked example) | The guide was accurate but written for a technical reader; a newcomer needs the concepts (dev set, held-out set, freeze, baseline) explained before the detail | docs only |
| 19 | 29 Nov | `e00ffef` | `docs/PORTFOLIO.md`: a portfolio write-up (pitch, two diagrams, decisions and trade-offs, stack, results slots, lessons, limitations, interview version) | The project is also a portfolio piece; a reader needs the story, the decisions and the honest limits in one page. Result slots stay empty until the held-out run is committed | docs only |
| 20 | 29 Nov | `cae4c54` | MIT `LICENSE`; `THIRD_PARTY_NOTICES.md`; the ESCI (Apache-2.0) and WANDS (MIT) licence texts in `spec/seed/`; the seed notice corrected; README gets a Next steps section; "all data is synthetic" reworded | Apache-2.0 requires the licence text to accompany the data, and the repository had no licence. About a fifth of the shop's product titles and queries are real public text, so "all synthetic" was inaccurate; the WANDS copyright line in the old notice did not match the published licence file | docs and licence files only |
| 21 | 29 Nov | `384ba54` | `tools/eval_retrieval.py`: the layer 1 (retrieval) evaluation: leave-one-out on the corpus's own incident records, hit@3/5, precision@3/5 and MRR with 95% intervals, a random-pick baseline, for the query the design intends (with the failing stage) and the query the agent sends today (no stage) | The brief asks for retrieval, reasoning and overall evaluation; retrieval had no measurement for this index, and the gold retrieval queries belong to the other line's corpus, so they cannot be reused | tested offline; *run* pending |
| 22 | 29 Nov | `8f57397` | `tools/reasoning_metrics.py`: the layer 2 (reasoning) aggregates from a finished run: citation validity as written, repaired and rejected; label correctness where the truth's evidence ids are comparable; top-1/top-3 and the confident-wrong count. Prints aggregates only | The brief asks for a reasoning layer; the other line's model judge failed its calibration, so this line measures what code can compute, and says what it cannot | tested offline |
| 23 | 29 Nov | `c4f88b5` | The paired comparison reads the scoring-policy hash from `policy.policy_sha256` in `metrics.json` (where the harness writes it); the test now uses that layout | My check of entry 11 looked for the hash at the top level, so it refused two valid runs; the test had been written to match the same wrong layout | tested |
| 24 | 29 Nov | `e4c9e17` | `tools/taxonomy_review_sheet.py`: a CSV for the person who confirms the failure pre-labels (the item, our outcome, the true causes, the pre-label, empty columns for the confirmed label and a note); written under `data/review/`, which is git-ignored | The taxonomy is pre-labelled by code and must be confirmed by a person before it is quoted; the sheet contains true causes, so it must stay out of git and out of prompts | tested offline |
| 25 | 29 Nov | `4ab0dfd` | `tools/publish_results.py`: copies a held-out run's metrics into `docs/review/results/` without the per-item rows, strips item ids from the taxonomy file, and fails if any held-out item id is left in a file it wrote | The held-out metrics contain per-item, truth-derived spreads and the taxonomy lists item ids per class; the results README promises aggregates only | tested offline |
| 26 | 29 Nov | `00cf227` | `docs/EVALUATION_REPORT.md`: the evaluation report of this repository (three layers, the comparison with the baseline, the failure taxonomy, limitations); the README, the guide, the portfolio write-up and this log updated with the held-out result | The held-out run is done; the documents no longer say it is pending, and each number cites its result file | docs only |
| 27 | 29 Nov | `5811e62` | The dates of entries 21 to 26, the evaluation report, the guide, the README and the deviation entry corrected from 30 Nov to 29 Nov | I had dated them one day ahead; today is 29 Nov | docs only |
| 28 | 29 Nov | `843ae88` | `Autonomous_RCA_Investigator_Illustrated_Eval_Report.pdf` at the repository root replaced by the evaluation report of this repository (5 pages, built from `docs/EVALUATION_REPORT.md`) | It is the deliverable the submission links to; the old one reported another implementation's numbers | the file; the technical report PDF is still the old one |
| 29 | 29 Nov | `4da78cc` | `Autonomous_RCA_Investigator_Illustrated_Technical_Report.pdf` at the repository root replaced by a 12-page technical report of this repository, built from `docs/TECHNICAL_REPORT.md` with three figures (`docs/assets/diagrams/`) | It is the deliverable the submission links to. The old report (27 Nov) predated the evaluation, tracing and Docker and said there was no held-out result. The new one keeps its design sections, condensed, and adds the evaluation, results by layer, failure taxonomy, tracing and deployment, design choices with alternatives, special settings and updated limitations | the file; the failure labels are still pre-labels until a person confirms them |
| 30 | 29 Nov | `5a095d0` | `tests/conftest.py` puts the repository root on the test path | Found by cloning the branch fresh and running the tests: seven test files that import the scripts in `tools/` failed at collection with `No module named 'tools'` on any clean machine (they only passed when the path was set by hand). Done in conftest, not in `pyproject.toml`, to avoid a merge conflict with the registry fix | tested on a clean clone: 21 passed |
| 31 | 29 Nov | (next commit) | Five public Langfuse traces from the held-out run listed in `docs/OBSERVABILITY.md`, the README, the technical report and the evaluation report; the deliverables map updated | The brief asks for a trace dashboard showing real query executions; the earlier traces came from a test fixture. These are real incidents of the held-out run, two passed and three failed | docs and PDFs |

## Evaluation results of this line

Every figure is in a file under `docs/review/results/` once the results commit is made (aggregates only; `tools/publish_results.py`).
The report that explains them is [EVALUATION_REPORT.md](EVALUATION_REPORT.md).

| What | Result | File |
|---|---|---|
| Dev, first run (20 incidents, one run, synthetic) | 5 passed, 2 errored | none committed (not quotable) |
| Dev after the crash fix (entry 9) | 6 of 20 passed, 0 errored | none committed |
| Dev after entries 11, 12 and 15 | 10 of 20 passed, 0 errored | `submitted_dev_v3_metrics.json` |
| `eval_b` held-out, one run (29 Nov) | pass 0.43 [0.32, 0.55]; outcome accuracy 0.68; abstention recall 0.40 [0.19, 0.63]; confident-wrong 0.00 | `submitted_eval_b_metrics.json` |
| Paired comparison with the rule-based baseline | difference −0.30 [−0.43, −0.17], rules better; abstention −0.45 [−0.65, −0.25]; strict row −0.32 | `submitted_fresh_comparison.json` |
| Failure pre-labels | 34 of 60 failed: 28 reasoning error, 6 unclassified; a person confirms | `submitted_taxonomy_eval_b.json` |
| Reasoning layer | citations valid as written 15%; reached a report 98%; top-1 right 74% on single-cause incidents | `submitted_reasoning_eval_b.json` |
| Retrieval layer | hybrid hit@3 0.92 with the stage, 0.42 with the agent's query today (chance 0.38) | `submitted_retrieval_eval.json` |

## Not changed, deliberately

- The gold sets, the scoring policy and the investigator's checklist, labelling and re-test logic.
- The held-out rule: `submitted` runs once on `eval_b`, from a frozen, committed configuration; no change after the freeze.
- No frontier model is part of the evaluated system.

## Known limitations still open

- Corpus 473 documents (entry 13).
- No refusal policy, PII handling or injection test in this line's investigator; the injection test is planned, the others are stated.
- The agent runs in the simulator's alert-time snapshot; two dev items stop at "not yet confirmable" because the re-test needs later data.
- Some tests fail on a clean machine, the same ones before and after these changes: 6 unit failures and 5 errors (a fixture that injects within five minutes of a reset, corpus-promotion and timeline tests, a checklist-end-time test), one test that reads the system clock, and one integration test that needs a corpus index. The first `GAPS.md` counted them earlier; none was introduced here (checked by running them with and without the changes).
