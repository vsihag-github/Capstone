# Autonomous RCA Investigator

Technical report, 30 November 2026. Team Beyond Tokens. Capstone Track B. The shop is simulated (about a fifth of its product titles and queries are real public text, `THIRD_PARTY_NOTICES.md`); every incident is generated.

## Summary

A drop in a shop's conversion rate tells you something is wrong, not what. We built an investigator for a simulated online shop. A detector notices the drop. The investigator then runs ten read-only checks, re-tests the drop on fresh data and asks a small hosted language model (Qwen3-8B, 8,192-token window) to rank the likely causes. Code checks every claim before anything goes into a report. Because the shop is simulated, we know the real cause of every test incident and can mark the investigator against it.

We tested it once, on 60 incidents it had never seen, from a configuration frozen beforehand. It passed 43% of them (95% interval 32% to 55%). A rule-based program with no model passed 73% (62% to 83%) of the same incidents, so the rules did better: the paired difference is −0.30 (−0.43 to −0.17), which our pre-registered rule reads as "rules better". The biggest gap is abstention. When the right answer was "inconclusive", the investigator said so 40% of the time and the rule-based program 85%.

Two other measurements help explain this. Only 15% of the model's rankings had correct citations as written, and the gate in our code made 98% of them usable. And search found a past incident with the same cause in its top three results 92% of the time when it was told which funnel stage had fallen, but only about as often as a random pick with the query the investigator actually sends today.

The rule behind the design is that code owns the numbers, the timing, the data checks, the signal labels, the ranking checks and the limits on what a report may say. The model only proposes an order for the causes and words a rationale, and it cannot make an unsupported citation valid. Retrieval adds context and is never treated as proof.

Sections: 1 Problem. 2 Design. 3 Why an agent. 4 Simulator and detection. 5 Tools and model gateway. 6 Labels, ranking gate and repair. 7 Retrieval corpus and index. 8 Tracing and deployment. 9 Evaluation design. 10 Results, three layers. 11 Failure taxonomy. 12 Engineering challenges. 13 Design choices and alternatives. 14 Special settings and data points. 15 Limitations and next steps. 16 Sources.

## 1. Problem and success criteria

Imagine a shop where people search, click, add to cart and buy. Conversion falls. The alert cannot say whether ranking degraded, stock ran out, a price changed, search slowed, a checkout stage failed, or the mix of visitors changed. Several changes can coincide, and a recent deployment can be irrelevant. A useful investigation checks competing explanations instead of telling one story.

A good output distinguishes a confirmed *drop* from a confirmed *cause*, cites a specific current-incident evidence record for every support or contradiction, preserves tool failures, and declines to diagnose when the checks do not justify it. The seven catalogued explanations are ranking, inventory, traffic mix, price or promotion, latency, delivery fee and payment failure. The task is hard because effects can be weak, delayed or local to one segment, session-attributed counts settle late, a clean baseline may not exist, and a fault may never trip the detector. Those cases must be recorded as incomplete or unavailable; forcing a cause to keep a demo moving would make the output untrustworthy.

The capstone adds constraints that shape the design: one hosted small model, an 8,192-token window shared by prompt and reply, at most 10 model calls per query, a corpus of 500 to 2,000 documents, a frozen gold set of 60 to 100 items, and no frontier model in the evaluated system.

## 2. System design

Two loopback-only Python/FastAPI programs run side by side: the world (port 8100) simulates shoppers, publishes telemetry and holds the operator interface that injects faults; the investigator (port 8200) hosts the detector, the investigation queue, the agent and the console. Their SQLite databases hold public telemetry, a separate sealed truth store, investigation checkpoints and a read-only retrieval index. A typed specification defines causes, thresholds, permitted tools and the action catalogue. `docker compose` runs both plus a read-only Streamlit viewer (8501).

<!-- SVG: architecture | Figure 1. The investigation path. Orange is the language model; green is code that decides. The truth store is read only by the scorer. -->

The boundary that matters: the model sees bounded published evidence and never the sealed fault label; a matched historical record can inform a follow-up but cannot replace a timestamped measurement from the active incident; the report is an audit trail of what was observed, not a claim that the problem is solved. Tests enforce the boundary: nothing the investigator imports reads the truth, and published artifacts are scanned for words that would give an injection away.

One incident, end to end (illustrative, not a real run): At 14:00 the buying rate falls from about 9% to about 7%; the detector alarms on the final buckets a few minutes later. The investigator runs its ten checks and finds a ranker configuration change at 13:40 and a drop in click-through, with price, stock, latency and checkout unchanged. The re-test on fresh final buckets confirms the drop. The model is asked to rank; it returns *ranking* first with Medium confidence, citing the click-share and configuration-change signals, and also lists *price* with a signal that belongs to another cause. The gate removes that citation, keeps *ranking*, validates the rest, and the report says: most likely a ranking change, a hypothesis, not a verified diagnosis, with the evidence ids attached. Had the evidence been thin, the report would have said *inconclusive*.

## 3. Why an agent, rather than only rules?

A fixed program is excellent at repeatable work: baselines, final buckets, running tools, labelling numeric signals, rejecting invalid citations. This project keeps those jobs in code. A model could help where branches multiply: connecting narrative text to measured signals, weighing competing explanations, noticing that a symptom needs another read-only check. The fair test is to run the same frozen incidents through a rule-based program and through the guarded agent, and compare error rates, abstentions and the accuracy of cited evidence, with their uncertainty.

We have now made that comparison (sections 9 to 11). On this simulator the rule-based program is the better investigator, mostly because it knows when to say "can't tell" and it handles two-cause incidents, which the small model does not. The model does add something: when it ranks a single-cause incident, its top cause is right 74% of the time. The other implementation of this project saw the same pattern on its own simulator and gold set, where a model deciding alone abstained correctly 30% of the time against 80% for code. So we treat the model as an assistant inside a constrained investigation and leave the verdict to the code.

## 4. Simulator, telemetry and detection

Shoppers move through search, click, add to cart and checkout. The shop publishes minute aggregates, sampled logs, change records and snapshots; seven days of generated history support comparison with clean earlier periods. Faults can be listed, previewed, injected and reset through the operator; a public episode marker starts the investigation lifecycle in the demo without revealing the sealed truth. (The evaluation harness does not use the marker; it builds each world and lets the detector alarm.)

Finality before findings: Session-attributed buckets are not final immediately. The detector (CUSUM monitors for the whole shop, each device, category and query type, and the checkout-start stage) uses final data and historical baselines, so an alarm arrives some minutes after the fault starts: in the held-out run the median alert delay was 15 minutes (90th percentile 25.5) and all 60 faults were detected. The false-alarm side was measured separately, on 24 simulated fault-free runs of 12 weeks each (`rca tune-detector`, `docs/detector-tuning.md`): across all 14 monitors the median was 15 alarms per 12 weeks (range 7 to 24; the target was 6 to 20, and 88% of runs fell inside it). The held-out incidents all contain a fault, so they cannot measure false alarms. A five-minute provisional signal exists for the demo and is labelled provisional; it cannot unlock diagnosis.

Fresh-data re-test: After an alarm the investigator checks post-trigger buckets, not the trigger bucket. The result is confirmed, waiting, recovered, not yet confirmable or unavailable. Waiting for settled data feels slow in a live presentation; the delay is intentional, because unsettled data can exaggerate or erase an effect.

## 5. Read-only tools and the model gateway

Thirteen registered tools give bounded, typed views of the incident: KPI time series, funnel comparison, segment breakdown, mix versus rate, change log, ranker configuration difference, price and promotion history, inventory, latency, query replay, document search, checkout diagnostics and text-evidence search. Each result records status, snapshot time, window, numbers and the reason when unavailable. A checklist read from the runbooks issues ten of them per incident (up to 20 are allowed), deduplicated, and stores each result as an evidence record with an id.

| Tool | What it contributes |
|---|---|
| `kpi_timeseries`, `funnel_compare` | locate the drop in time and by funnel stage |
| `segment_breakdown`, `mix_vs_rate` | which device, category or query type; changed traffic mix versus a within-segment fall |
| `change_log`, `config_diff` | what changed and when; the ranker configuration difference (timing, not causality) |
| `price_promo_history`, `inventory_stats`, `latency_stats`, `checkout_diagnostics` | discriminate explanations that give similar conversion symptoms |
| `replay_queries` | replay a sample of queries against the ranker |
| `search_evidence_text`, `search_docs` | current-incident text artifacts; dated historical records (hints only) |

Model gateway: One client speaks to an OpenAI-compatible endpoint; code and tests can use a fake transport. The gateway serialises calls, applies per-purpose output limits, counts every attempt (retries included) against a budget, and redacts stored exchanges. Keys live in the environment only.

The endpoint, measured: The upGrad endpoint serves Qwen3-8B behind a gateway with a 8,192-token window shared by input and output: on 28 November a prompt of 8,000 tokens was accepted and 8,300 was rejected with HTTP 400, and an output request above 1,024 tokens was rejected. The design stays inside it: the ranking prompt is one fixed table of signals grouped by cause, so it is about the same size every time. On the 20 dev calls it averaged 3,570 tokens (largest per-item average 3,620) against a cap of 6,000. The call budget was 12 and is now 10 (the Track B limit; one step is one model call, retries included); all 60 held-out incidents stayed within that budget, with a mean of 3,550 tokens per incident. Whether a larger window would help was not tested.

## 6. Labels, the ranking gate and the repair

Labels (code): `labels.py` marks each of the 23 non-text catalogue signals `supports`, `contradicts`, `neutral` or `unavailable` against thresholded tool records. Provisional, wrong-snapshot, failed and missing records can never become supporting citations; missing data is unavailable, never zero.

Ranking (model): For a confirmed drop, Qwen3-8B receives a compact table: for each cause, its signals with their labels, evidence ids and whether time alignment is required. It returns strict JSON: abstain, or an ordered list of candidates, each with a confidence, the signal ids it relies on and contradicts, and a rationale.

Gate (code): `validate_ranking` checks every cited signal against the labels, every acknowledged counter-evidence, and the confidence rules: *High* needs two independent supporting signals, time alignment, no missing critical signal and no contradiction. A ranking that fails once gets one revision; failing again, it goes to human review.

Repair (added on 28 November, after the dev runs): On the 20 practice incidents, five rankings were rejected twice because the small model cited real signals that belong to *other* causes. `repair_citations` now keeps only the supports that code labelled `supports` for that cause and sets the contradictions from the labels; a candidate left with no support is dropped. An invented signal id, an unknown cause or an invalid abstention is never repaired and still fails the ranking; every repair is logged and the raw proposal is kept. The practice score rose from 6 to 10 of 20 with this and two other changes.

## 7. Retrieval corpus and index

Corpus: 450 scripted incident records (single-cause, two-cause, false-lead, transient, inconclusive) and 23 reference documents (7 architecture, 7 configuration, 9 runbooks): 473 documents, below the Track B minimum of 500, because the plan's 50 hand-written records were never supplied. Deterministic fact cards, seeded and derived from the specification, set ids, dates, causes, slices, headline numbers, severity, outcome and change ids; a model drafted only the prose, under structural checks (four sections, 250 to 500 tokens, every fact number in the body) and a semantic audit of 17 rules that all 450 records pass. The prose was AI-assisted (`corpus/PROVENANCE.md`) and no human review is claimed. Records use change-id ranges outside the scoring incidents and predate the scoring cutoff, as a leakage guard.

Index: SQLite with a keyword index (FTS5) and one 384-dimension vector per chunk. Search is hybrid (keyword and vector ranks merged by reciprocal-rank fusion, k = 60), filters by date before ranking (the cutoff is exclusive) and fits its answer to a token budget. Slice words are stripped from the embedded text so the same failure on another slice can match. Embeddings come from the upGrad endpoint (`bge-small-en-v1.5`, 16 texts per request, retry on 429 and 503); a pinned local ONNX copy of the same model is the offline fallback, and on a check the two gave identical vectors (cosine 1.0).

Place in the workflow: Retrieval runs only after a ranking has passed the gate, returns at most three dated pre-incident records, and labels them hints. It is on no decision path.

## 8. Tracing and deployment

Langfuse: One trace per investigation: a root span `investigation`, a `tool:` span per tool call, an `llm:` generation per model attempt with token counts, and an `event:` span for each stored step. No key and no prompt text is recorded unless `RCA_TRACE_CONTENT=1`, and a broken Langfuse never fails an investigation. Evaluation scores can be attached to traces through a file of investigation-to-trace ids. Five public traces from the held-out run are shared (two passed, two failed with a wrong cause, one that named a cause when "inconclusive" was right): [1](https://us.cloud.langfuse.com/project/cmwsajm6x09ypad0evz2p8836/traces/ddf8140a5985deaaee821166fcf4b95f); [2](https://us.cloud.langfuse.com/project/cmwsajm6x09ypad0evz2p8836/traces/1ccaf2aba07a9ec7bcb30b14d0aa6c75); [3](https://us.cloud.langfuse.com/project/cmwsajm6x09ypad0evz2p8836/traces/8a6b5160f26ea235dc3dcd7a8f0dc0ef); [4](https://us.cloud.langfuse.com/project/cmwsajm6x09ypad0evz2p8836/traces/d5e7f4840dba13bd4598c667b85a2e41); [5](https://us.cloud.langfuse.com/project/cmwsajm6x09ypad0evz2p8836/traces/ae531a80ea49a5854b6c0e56d6d5fd36). Prompt text is off in them by default, so they show ids, counts, timings and token usage.

Deployment: `docker compose up --build -d` starts an init step (catalogue and seven days of history), the shop, the investigator and the Streamlit viewer, bound to 127.0.0.1, with a read-only root filesystem, dropped capabilities, a non-root user and no secret in the image. It was run on a Mac on 28 November: after one fix (an editable install, because the code finds `spec/` and `corpus/` next to its source tree) the shop was healthy and the investigator answered its health check. On 29 November a fresh clone of the pull-request branch built and started all three services healthy, with the init step exited cleanly. The htmx console holds the controls (human review, retry); the Streamlit viewer is read-only.

## 9. Evaluation design

Gold sets: Generated by script from the specification, then frozen with hashed manifests: `eval/` (80 incidents, 20 for tuning and 60 held out) and `eval_b/` (60 fresh incidents, a second held-out set). Each item has a family (single numeric, single text-supported, two-cause, outside the catalogue, transient, missing evidence), an expected outcome (cause list, inconclusive, no confirmed drop) and a pass rule. Where no cause is knowable, abstaining is the right answer. What a system may see is separated from the sealed truth.

Scoring: `spec/scoring_policy.toml` records every scoring decision; its hash is written into each frozen configuration. Each incident is passed or failed by code under its own rule; intervals are 95% bootstrap intervals; paired comparisons use a paired bootstrap and an exact McNemar test.

Freeze, guard, one run: Tuning happened only on the 20 practice incidents. Before the final run the configuration (code tree, corpus files, call budget, scoring-policy hash, eval set; hash `74c1b14a…`) was committed and tagged. A guard then allowed the run only if the manifest, the policy and the exact source tree matched, no run existed yet (a lock file), and a person confirmed by name. The system is barred from the first held-out set, which another implementation had already spent, so `eval_b` was its only held-out set. A merge of documents into the branch during the run left the source-tree hash identical to the frozen one. After the run, one file under `src/` changed: the read-only Streamlit viewer, `src/rca/ui/streamlit_app.py` (two fixes after a first live look). Every other file under `src/`, and the corpus, is identical to the frozen version; `git diff 6cfbfa7 HEAD --stat -- src` against the frozen commit shows that single file.

Pre-registered decision: Before the run: the primary metric is pass per incident, compared by a paired bootstrap with the rule-based program's run on the same set; *supported* if the lower bound of the difference is above 0, *rules better* if the upper bound is below 0, otherwise *not supported*. A strict secondary row never counts an item with a model failure as a pass, so a dead endpoint cannot score as a correct "can't tell".

Three layers: (1) Retrieval: does search find useful past incidents. (2) Reasoning: are the claims backed by evidence. (3) Final result: is the answer right and within budget.

## 10. Results

### 10.0 How the practice score moved (20 incidents, used for tuning)

| Step | Passed | What changed |
|---|---|---|
| First run | 5 of 20 (2 errored) | none yet; two incidents crashed the report step |
| After the crash fix | 6 of 20 | the report step publishes the validated attempt's ranking |
| After the repair, the 10-call limit and hosted embeddings | 10 of 20 (0 errored) | mix-ups in citations repaired in code; budget 12 to 10; corpus index built with the upGrad endpoint |
| Then frozen | held-out: 26 of 60 | no change after the freeze |

The practice set is 20 incidents, so its scores are noisy and are used only to find and fix defects.

### 10.1 Final result (60 unseen incidents, one run)

<!-- SVG: results | Figure 2. Pass rate with 95% intervals: the investigator against the rule-based baseline, and the investigator by incident family. -->

| Measure | This investigator | Rule-based baseline |
|---|---|---|
| Pass rate | 0.43 [0.32, 0.55] | 0.73 [0.62, 0.83] |
| Outcome accuracy | 0.68 [0.57, 0.80] | not compared |
| Correct abstention (20 incidents where "inconclusive" is right) | 0.40 [0.19, 0.63] | 0.85 |
| Confident-wrong answers | 0.00 | 0.13 |
| Detected / within the call budget / errors | 100% / 100% / 0 | n/a |

Paired differences (investigator minus baseline): pass rate −0.30 [−0.43, −0.17], reading *rules better*; correct abstention −0.45 [−0.65, −0.25]; confident-wrong −0.13 [−0.22, −0.05]; strict row −0.32 [−0.45, −0.18]. The fewer confident-wrong answers are a consequence of the investigator never claiming High confidence (all 46 rankings were Medium, right 41% of the time), not evidence of better judgment. The strict row moves the pass rate by only 0.02: very few items failed because of the endpoint or the validator.

Where it loses: Evidence missing: 0 of 8 passed. Cause outside the catalogue: 1 of 6. Two causes: 3 of 12, with no usable share split (the share error is at its maximum, 0.5). When evidence is missing or the cause is not in the catalogue, the model still proposes causes that pass the gate. Where it works: single numeric causes 0.65 [0.45, 0.85] and transient dips 6 of 6.

### 10.2 Reasoning layer

Computed by code from the run; no model judge is used (in the other implementation the judge failed its calibration).

| Measure (47 incidents got a ranking attempt) | Result |
|---|---|
| Citations valid exactly as the model wrote them | 7 of 47 = 15% [6%, 26%] |
| Needed the code's repair of a mix-up | 23 of 47 = 49% [34%, 64%] |
| Remaining (valid after unsupported candidates were dropped; inferred from the event log) | 17 of 47 |
| Rejected by the gate in the end / reached a report | 1 of 47 / 46 of 47 = 98% |
| Top cause right, single-cause incidents with a cause list | 25 of 34 = 74% [59%, 88%] |
| Both causes in the top three, two-cause incidents | 3 of 11 = 27% [0%, 55%] |
| Decisive-evidence labelling | not comparable (evidence ids differ from the truth's) |

Left to itself, the small model almost never cites correctly; the gate is what makes its output usable. A person's rating of report faithfulness was not done.

### 10.3 Retrieval layer

Leave-one-out on 360 scripted incident records that name a cause: each record is a query; itself and newer records are invisible; a result is relevant if it shares a cause. Random pick: hit@3 0.38, precision 0.15.

<!-- SVG: retrieval | Figure 3. Retrieval hit@3 with and without the failing stage in the query. The dashed line is a random pick. -->

Full retrieval table (hit and precision at 3 and 5, MRR over the top five; 95% intervals):

| Query / mode | hit@3 | hit@5 | precision@3 | precision@5 | MRR |
|---|---|---|---|---|---|
| with stage / keyword | 0.73 [0.68, 0.77] | 0.80 [0.76, 0.84] | 0.43 [0.40, 0.47] | 0.38 [0.35, 0.41] | 0.62 [0.58, 0.67] |
| with stage / vector | 0.89 [0.86, 0.92] | 0.92 [0.89, 0.94] | 0.67 [0.63, 0.70] | 0.65 [0.62, 0.69] | 0.79 [0.76, 0.83] |
| with stage / hybrid | 0.92 [0.89, 0.94] | 0.96 [0.94, 0.98] | 0.63 [0.60, 0.66] | 0.57 [0.55, 0.60] | 0.78 [0.75, 0.81] |
| agent today / keyword | 0.32 [0.28, 0.37] | 0.49 [0.44, 0.54] | 0.15 [0.13, 0.18] | 0.16 [0.14, 0.18] | 0.25 [0.22, 0.29] |
| agent today / vector | 0.46 [0.41, 0.52] | 0.56 [0.51, 0.61] | 0.21 [0.18, 0.24] | 0.18 [0.16, 0.21] | 0.32 [0.28, 0.36] |
| agent today / hybrid | 0.42 [0.37, 0.47] | 0.64 [0.59, 0.69] | 0.16 [0.14, 0.18] | 0.16 [0.15, 0.18] | 0.30 [0.27, 0.33] |
| random pick | 0.38 | 0.54 | 0.15 | 0.15 | 0.29 |

With the stage in the query, hybrid search reaches hit@3 0.92 [0.89, 0.94], hit@5 0.96, MRR 0.78; vector and hybrid are clearly better than keyword (0.73) and about equal to each other. With the query the investigator actually sends (no stage), hit@3 is 0.32 to 0.46 and precision 0.15 to 0.21: about at chance. Retrieval is on no decision path, so it cannot change the pass rate; the first improvement is to pass the confirmed stage into the query. The corpus is scripted and the stage correlates with the cause in how it was generated, so real incidents would score lower.

## 11. Failure taxonomy

Each failed incident is pre-labelled by code from its trace into F1 wrong tool or plan, F2 misread evidence, F2c context lost, F3 wrong ranking or attribution, F4 invalid output, F5 unsupported claim, F6 budget or loop, F7 retrieval miss, rolled up into the four classes the capstone asks for. No person has reviewed these labels. They are a first sort made by code, so treat the class counts as indicative, not as a verified diagnosis of each failure.

| Class | Pre-labelled (34 of 60 failed) |
|---|---|
| Reasoning error (wrong ranking or attribution, misread evidence) | 28 |
| Retrieval miss | 0 |
| Tool-call error (wrong tool, invalid output, budget) | 0 |
| Hallucination (unsupported claim) | 0 |
| Unclassified (no cause in the trace) | 6 |

The zeros need care. *Retrieval miss* cannot fire: retrieval is on no decision path and the trace cites no documents (retrieval is judged in 10.3). *Hallucination* is read from claims in the trace and the gate removes unsupported claims before a report; the raw rate is the 85% of rankings that needed repair or filtering. *Tool-call error* is a real zero: no run errors, no budget overruns, and the fixed checklist always includes the critical tools.

## 12. Engineering challenges

Finality versus speed: Running the checklist at wall-clock "now" once made final evidence look provisional; bounding comparisons at the last final bucket keeps both data and the guard. Reliable alarms across episodes: Detector state can remain "in alarm" after a fault; the lifecycle now re-arms at the first post-injection final bucket. Misleading evidence: A deploy log, a price change or a retrieved record can coincide with a drop by chance, so labels check alignment, status and thresholds, and the gate checks cited support and counter-evidence. A crash found on practice data: After a filtered first model attempt, a clean retry wrote no filter event, and the report step published the first attempt's copy, failing its own order check on 2 of 20 incidents; it was reproduced offline, fixed and tested. A silent skip: The test runner resumes by default and skipped a re-run, so a "fresh" practice run changed nothing; fresh runs now need a flag. A harness assumption: The harness investigates once at alert time, so two incidents stopped at "not yet confirmable" where the live system would re-check later. A dead endpoint would pass: On items whose right answer is "inconclusive", a model outage would score as correct, which is why the strict row exists.

## 13. Design choices and alternatives

| Choice | Alternatives considered | Why this one |
|---|---|---|
| Code owns the verdict; the model proposes an order | the model decides alone; code only | a model alone abstained correctly 30% against 80% for code (other implementation's evaluation); here only 15% of its rankings cited correctly as written |
| One revision, then repair of mix-ups only | reject any bad ranking; repair everything | rejecting lost 5 of 20 practice answers; repairing everything would hide invented ids, which signal an unreliable answer |
| Typed, read-only tools with validated arguments | model-written queries or code | bounded, auditable, safe; the model never touches the data |
| A fixed ten-call checklist | a model-planned tool loop | deterministic and inside the 10-call limit; the cost is no adaptive checks (a next step) |
| Re-test on fresh final data before ranking | rank at the alarm | avoids ranking noise; the cost is waiting and some "not yet confirmable" stops |
| Hybrid search (keyword and vector, rank fusion) | keyword only; vector only | measured: hybrid is about equal to vector and clearly better than keyword |
| Hosted embeddings with a local fallback | local only | the brief provides the endpoint; the vectors are identical (cosine 1.0) |
| Slice words stripped from embedded text | embed the full text | the same failure on another slice should match; the slice stays in the metadata |
| Scripted corpus from deterministic fact cards | free model-written records | reproducible facts; prevents contradictions and leaked answers; the cost is realism |
| Freeze, guard and one run enforced in code | a convention | a tuned number is not a measurement; the guard refuses a changed tree, policy or set |
| A strict secondary row | the primary row only | a dead endpoint cannot score as a correct "can't tell" |
| Metrics computed by code; no model judge | a model judge for reasoning | the other implementation's judge failed its calibration |
| htmx console plus a read-only Streamlit viewer | Streamlit only | review and retry need server-side forms; Track B asks for Streamlit |
| Prompt text off in traces by default | always record | privacy; tokens, ids and timings are still recorded |

## 14. Special settings and data points

| Setting or data point | Value | Why |
|---|---|---|
| Model window, prompt cap, output cap | 8,192 / about 6,000 / 1,024 tokens | measured on the endpoint on 28 November; the cap leaves room for the reply |
| Model call budget | 10, retries included | the Track B limit (it was 12) |
| Per-call seed | derived from the investigation, purpose and attempt | repeatable calls |
| Detector thresholds | tuned on 24 fault-free paths of 12 weeks, 300 fault onsets per cell | keeps false alarms low while alerting in minutes |
| Corpus dates | records from 1 Jan 2025 to 30 Sep 2026; scoring incidents on or after 1 Oct 2026 | no record can postdate an alert |
| Real public text in the shop | about 20% of products and queries (ESCI, WANDS) | to look real; prices, behaviour and faults are simulated |
| Share tolerance floor | 0.10 | a tighter share target is not meaningful for compound incidents |
| Intervals | 95% bootstrap, 10,000 resamples, fixed seed | wide with 60 items, and said so |
| Held-out sets | `eval_b` only for this system | the first set was spent on other systems |

## 15. Limitations and next steps

Limitations: Sixty incidents and one run give wide intervals; a difference under about 0.15 cannot be told from noise. The baseline's rows come from another implementation's simulator: same incidents, not proven identical worlds (the planned check, running the rule-based system on the practice set here, is not done). The corpus has 473 documents, below the minimum of 500, with AI-assisted prose and no human review. Confidence is always Medium, so the confident-wrong rate says little about calibration. There is no refusal policy or personal-data handling, and the real model has not been tested against prompt injection; label correctness is not comparable; report faithfulness was not rated by a person. Retrieval is judged on a scripted corpus. Generated incidents are not independent real-world evidence.

Safety controls in place: The truth store is outside the tool path; tools are read-only and time-bounded; the gateway keeps model output inside a call budget and redacts exchanges; untrusted text is marked as data in prompts and escaped in the console; a failed or rejected ranking stays visible in an append-only trace and goes to human review; no repair is ever executed. An offline suite of five tests (`tests/unit/test_injection_guardrails.py`) plays a model that obeys an instruction planted in a tool result. It checks that the planted text reaches the model only as quoted evidence, cut to 300 characters; that a cause with no supporting signal is removed; and that an invented cause, High confidence on a single signal and an evidence id from another investigation are rejected and handed to a person. The model in those tests is scripted, so they show that the checking code holds; the real model has not been tested against prompt injection. The checks confirm that every claim is backed by evidence the code labelled, but they cannot stop a model from ordering causes wrongly when each of them has real support.

Next steps, in order: (1) Refuse to rank when evidence is missing or the cause is outside the catalogue; this is the largest single gap. (2) Pass the confirmed stage into the retrieval query. (3) Produce a share split for two-cause incidents or decline to. (4) Re-check "not yet confirmable" incidents later, as the live system does. (5) Run the rule-based system here on the practice set to confirm the comparison's validity. (6) Test the real model against prompt injection (only the checking code has been tested, with a scripted model), then add refusal and personal-data handling. (7) Supply the 50 hand-written records and a human review. (8) A window-sensitivity test (shrink the prompt budget on the practice set) and a larger-window comparison, to separate the model from the design.

In short, the prototype gets from a simulated alarm to cited, bounded evidence reliably, and we measured it carefully: a frozen configuration, a single run, a no-model baseline to compare with, and the results split by layer. It does not beat the baseline. The reasoning results show why the verdict has to stay in code: the model proposes, and the checking code is what gets the citations right.

## 16. Sources and reproducibility

All paths are relative to the repository. Design and status: `README.md`, `docs/PROJECT_GUIDE.md`, `docs/CHANGES.md`, `docs/deviations.md`. Evaluation: `docs/EVALUATION_REPORT.md`, `docs/review/EVAL_PLAN_THEIRS.md`, `docs/review/configs/submitted-frozen-v1.json`, results in `docs/review/results/` (`submitted_eval_b_metrics.json`, `submitted_fresh_comparison.json`, `submitted_reasoning_eval_b.json`, `submitted_retrieval_eval.json`, `submitted_taxonomy_eval_b.json`). Code: `src/rca/agent/` (checklist, labels, ranking, `model_ranker.py`, retest, runner), `src/rca/llm/`, `src/rca/rag/`, `src/rca/harness/`, `src/rca/obs/`, `tools/`. Run: `docker compose up --build -d`, or `uv run rca start`; the evaluation commands are in the README. Licences of the data and models used: `THIRD_PARTY_NOTICES.md`.

Reproducing the results: After `uv sync` and a `.env` with the two endpoint keys: `uv run python -m rca.harness.fresh --verify --out eval_b` checks the held-out set's hash (`6f96f300…`); `RCA_EMBEDDER=remote uv run --env-file .env rca build-corpus --allow-incomplete` builds the index; `uv run --env-file .env python tools/eval_run.py --split dev --system submitted --fresh` repeats the practice run; `uv run python tools/eval_retrieval.py` repeats the retrieval layer without any model call. The held-out run itself is refused a second time by the guard; its lock and log are kept with the results.
