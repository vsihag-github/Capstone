# Limitations

Status: written from the design, `docs/deviations.md`, `docs/review/CORPUS_AUDIT.md` and the stream summaries on 24 Nov 2026. These are
known limits, stated plainly. Where a number appears it is cited to its file. The held-out runs happened on 25 Nov and 26 Nov 2026; where a limit shows up in
those results the row says so.

## What the results can and cannot say

| # | Limitation | What it means for a reader | Source |
|---|---|---|---|
| L1 | **All data is synthetic and comes from one generator.** The shop, the shoppers, the incidents, the corpus and the truth are made by this project's simulator and scripts | every number describes the simulator, not real incidents; we make no claim of real-world accuracy | `docs/deviations.md`; EVAL_PLAN s7 |
| L2 | **The corpus is not rich.** 1,000 records use 665 distinct words in about 179,000, and 33% of sentences occur 30 or more times | retrieval looks easier or harder than it would on real text in ways we cannot tell; do not read retrieval scores as real retrieval quality | `CORPUS_AUDIT.md` "Scaling to 1,000" |
| L3 | **Corpus and gold set share a generator**, so a look-alike past incident exists for every evaluation incident | Full agent against Agent without retrieval measures retrieval on synthetic look-alikes, not on real history | EVAL_PLAN 1.5 |
| L4 | **No hand-written corpus records.** The 50 genuinely hand-written records and the human review of the corpus were not done (`corpus/REVIEW.md` is unsigned) | the programme template asks for a "real" corpus; the hand-written cohort was the planned test of generalisation | `docs/deviations.md` 16 Nov and 23 Nov |
| L5 | **Small samples, wide intervals.** 20 dev, 60 held-out incidents (28 single, 12 compound, 20 no-knowable), 30 follow-ups, 80 queries, 15 + 15 refusals | at p = 0.5 the 95% half-width is about 0.13 for 60 incidents and 0.25 for 15 items; we claim no system difference under about 0.15 | EVAL_PLAN s5 |
| L6 | **Share error is scored on about 10 compound incidents** (12 held-out compounds, 2 of them same-stage and excluded) | only the interval is meaningful | `streams/s1.md`; EVAL_PLAN 2.4 |
| L7 | **Counterfactual truth is noisy.** The share spread across three seeds is up to 0.12 (0.03-0.05 in the early planning measurement, up to 0.11 on dev) and depends on the convention (Shapley or alone-effect, which differ by at most 0.035 on 3 compounds) | no share target tighter than about 0.10 is meaningful | `streams/s1.md`; EVAL_PLAN Appendix A |
| L8 | **Aggregate telemetry cannot separate two causes that hit the same funnel stage.** The shop publishes counts per bucket, not sessions | such pairs are reported as "not determined" (2 of the 12 held-out compounds) | `streams/s1.md`; `streams/s2.md` |
| L9 | **One model, one endpoint, one week.** Qwen3-8B only; no second model to test robustness | we cannot say whether the design works for another small model | EVAL_PLAN s7 |
| L10 | **The judge is the same small model** and is validated on about 30 outputs per round; the kappa interval is about +/-0.25 | the judge result is "weakly validated"; items below kappa 0.6 become human-only | EVAL_PLAN 2.3 and s7 |
| L11 | **Wording of the gold text items is drafted by a model.** Answers are derived by code, but follow-ups, refusal prompts, retrieval queries (including the 30 "free-written" ones) and planted items were drafted by Claude and audited by code | a style that the model finds easy may favour the evaluated 8B model, and a human review of the cards has not happened yet | `streams/s1.md` departures 5 and 6 |
| L12 | **Held-out truth is readable in the repository** (`eval/truth/`) | independence rests on process and an import boundary, not on a sealed store | `docs/deviations.md` 23 Nov |
| L13 | **The week-1 gate was missed.** The evaluation set was not frozen before the first agent foundation code; the tag `eval-frozen-v1` exists and the order was kept afterwards | a reviewer may doubt independence; mitigation: no LLM node is written before the tag and the Rule-based baseline and Single-prompt baseline baselines | `docs/deviations.md`; EVAL_PLAN 1.6 |
| L14 | **Text-decisive incidents are weak-number incidents.** The simulator cannot hide the numbers, so "the text decides" means "the numbers are close to the 10% floor and three artifacts point at the cause" | the text-reading skill is tested less purely than intended | `docs/deviations.md` 23 Nov |
| L15 | **The generator's effect knobs are starting guesses.** Requested and measured effects differ (for example ranking asked 0.30, measured 0.357 on a dev incident) | the cards quote the measured effect; do not read requested values | `streams/s1.md` |
| L16 | **The trigger-bucket window is a departure from the old checklist.** The agent must use it too | results cannot be compared with the older window; effects are about 5x less diluted | `docs/deviations.md` 23 Nov |
| L34 | **Learnable gold patterns (accepted, not fixed).** All transient dips share one shape; every compound's two causes start 5 minutes apart; all evidence-missing items of the change-log kind (GH-54, 56, 58, 60) are shop-wide and alike | a system could learn the pattern instead of the evidence; read the transient, compound and change-log rows as one pattern each, not as independent cases | `docs/GOLD_REVIEW_GUIDE.md` flag 9; `docs/review/GOLD_REVIEW_LOG.md` decision 9 |
| L35 | **Scoring decisions were made after the gold set was generated and before the tags** (`spec/scoring_policy.toml`): 10 ids are excluded from a metric, 4 evidence-missing items accept a cause named below High, and the text-supported pass rule is contested | the policy is hashed into every frozen config, so it cannot change after a run; every rule's effect is shown before and after (on Rule-based baseline dev, rule 3 moves the pass rate from 0.55 to 0.70) | `docs/EVALUATION_DATASET.md` "Scoring decisions"; `docs/deviations.md` 24 Nov |
| L36 | **Follow-up, refusal and guardrail replies are scored from a classified stance**, not from free text: the scorer applies the rules to the stance, the cited tools and the validator's verdict | who or what assigns the stance (the system's structured output, a person, the judge) must be stated with each result | `src/rca/harness/score_text.py` |
| L37 | **Two held-out incidents are never detected** (the detector raised no incident in 2 of the 60 worlds, found by the first held-out run on 25 Nov). They count as failed for every system, so they do not change a comparison between systems but lower every absolute pass rate by up to 2 of 60. A sensitivity analysis on the 58 detected incidents is reported beside the headline | the review flagged the weakest items as a detection risk (`docs/review/GOLD_REVIEW_LOG.md` section 7); `docs/review/results/` |
| L38 | **Held-out run 1 of the Full agent had no retrieval** (harness defect found 25 Nov; fixed, run 2 recorded); run 1 equals the agent without retrieval | `docs/deviations.md` 25 Nov; `docs/EVAL_METRICS.md` H2 |

## What was not run

| # | Limitation | State |
|---|---|---|
| L17 | **Superseded:** the agent loop, the Single-prompt baseline and the Agent without retrieval are built and each has one held-out run (`docs/EVAL_METRICS.md`) | design only (`docs/review/AGENT_DESIGN.md`); blocked by the freeze tag |
| L18 | **Partly superseded:** held-out runs, the reranker comparison and a (negative) judge calibration are done. Still not run: the determinism check, live injection and personal-data runs, follow-up questions through the model, the planner and labeler evaluations, the context ladder | EVALUATION_RESULTS.md renders "pending" until the artifacts exist |
| L19 | **Docker ran once, on one Mac (26 Nov)**: the three services came up healthy with the live path; the clean-machine install test and the GitHub CI workflow have not run | `docs/DEPLOYMENT.md` status; static tests (`tests/unit/test_docker_files.py`) |
| L20 | **Calls per investigation, latency of long outputs, and the effect of thinking off are assumptions or extrapolations** | 45 tokens per second is measured; a 700-token reporter output (about 15 s) is extrapolated (EVAL_PLAN s4) |
| L21 | **Superseded (26 Nov): real Langfuse traces of agent investigations exist and are in the report.** Earlier text: The smoke trace (23 Nov) shows the wiring works | `docs/report/OUTLINE.md` R6 |
| L22 | **Rule-based baseline passes 12 of 13 scripted incidents.** CL-13 (a delivery-fee change and a price promotion) finds only the delivery fee, because the backfill writes no promo-code errors | `streams/s2.md` (`xfail`); re-check on live shop data |

## Product limits

| # | Limitation | Note |
|---|---|---|
| L23 | **A demo shop only.** Actions run through the demo shop's admin API and are refused for any other host | by design (`docs/SECURITY.md`) |
| L24 | **Six catalogue actions.** The model cannot invent a remedy | `spec/actions.toml` |
| L25 | **Detector onset is early by up to 15 minutes** and a noisy small slice can place an incident's onset up to 45 minutes early | `docs/deviations.md` step 4; `streams/s2.md` |
| L26 | **Very early investigations may say "evidence missing".** An hourly snapshot older than the trigger cannot contradict a cause | `streams/s2.md` (CL-08 at 40 minutes) |
| L27 | **The endpoint is shared**: one active request per key for the whole team | planning rule; a reservation schedule, not a technical lock (EVAL_PLAN s4) |
| L28 | **Rate and token limits are as published, not verified by us**: 60 requests a minute, 8,192 tokens, `max_tokens` up to 1,024 | `ENDPOINT_CHECK.md` |
| L29 | **The Medium confidence level is our definition**, because the spec leaves it open | `docs/deviations.md` 23 Nov |
| L30 | **The first corpus audit found every record inconsistent**; the records were regenerated on 22 Nov. Retrieval numbers from before that are retired | `CORPUS_AUDIT.md` |
| L31 | **The unit suite is slow** (about 4 minutes, the whole suite about 10) | `streams/s4.md`; CLAUDE.md |
| L33 | **Detection is not instant: an incident opens about 10 to 15 minutes after a fault** (5-minute bucket + 5 minutes for sessions to finish + 30-second poll), and the monitors "learn" for about 10 minutes after a fresh start. A speed-for-trust trade tuned to about 12 weeks between false alarms; faster event-count signals are the production answer | README "Why an incident appears 10 to 15 minutes after a fault"; `tools/demo_prewarm.py` pre-warms the demo |
| L32 | **Windows and macOS installs were not tested by this stream** | see INSTALLATION.md for what was verified |

## What we do not claim

Real-world accuracy; that hybrid retrieval beats keyword retrieval; any absolute retrieval quality (chance is 0.30 / 0.43 on the old 50 queries);
that the judge is validated beyond its measured agreement; any difference smaller than its interval; cost in money; any held-out number from a second
run presented as the first; and that an 80-token digest is sufficient before the fidelity evaluation on live data says so (EVAL_PLAN s7).

| L39 | **Confidence is ordinal, not calibrated.** On held-out, accuracy at High confidence is below accuracy at Medium for the rule-based system (0.72 against 1.00) and the agent (0.81 against 1.00) | read High / Medium / Low as an ordering of the evidence, not a probability (`docs/review/REPORT_REVIEW.md`) | `docs/report/REPORT.md` section 6 |
| L40 | **The model path cannot decline.** In the follow-up code the model's output type has no decline field, so only the code rules can refuse; running the 30 refusal items through the model cannot raise the 6 of 15 | the refusal target of 15 of 15 is not met | `refusal_classifier_gold.json`, `docs/review/REPORT_REVIEW.md` |
