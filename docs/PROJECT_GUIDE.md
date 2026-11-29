# Project guide: the Autonomous RCA Investigator, end to end

Written 29 Nov 2026 for anyone who needs to understand the whole project: what it is for, how it works, how it is evaluated, what
is finished and what comes next. It explains; it does not claim results that do not exist. Every number is tied to a file or says it is
pending. The shop is simulated; about a fifth of its product titles and search queries are real public text (section 4). Two implementations are discussed and kept apart: **this line** (this repository, `vsihag-github/Capstone`,
the one submitted) and the **other line** (`deepak-m1shra/agentic-ai-capstone`, a separate implementation of the same idea whose
evaluation machinery was imported here).

Contents: **0 start here, in plain words (read this first)**, 1 the idea, 2 the constraints, 3 the system map, 4 the simulated world, 5 detection, 6 the investigation, 7 retrieval,
8 evaluation, 9 failure taxonomy, 10 guardrails, 11 observability, 12 deployment and front ends, 13 history and how to read the
other line's results, 14 status and what to do next, 15 glossary, 16 file map.

---

## 0. Start here, in plain words

If you read nothing else, read this section. Everything after it is the same story in more detail.

### 0.1 What the project is
An online shop notices that fewer visitors are buying. Something changed, but what? A person would spend hours checking charts. This
project is an **AI detective** for that job. It notices the drop, runs a set of read-only checks (like an analyst opening dashboards),
asks a small language model to suggest which cause is most likely, and then **a normal program double-checks everything the model
says** before anything is reported. The shop is simulated, so we always know the real cause, which lets us grade the detective.

### 0.2 One incident, start to finish (an invented example, not a real run)
1. Monday 14:00: the shop's buying rate falls from about 9% to about 7%. A watcher program (the *detector*) raises an alarm.
2. The investigator runs about ten checks: the sales funnel, the change log, price history, stock, delivery fees, page speed...
3. It finds that a search-ranking setting was changed at 13:40, and that visitors stopped clicking through to products.
4. It re-checks with fresher data: the drop is still there, so it is real and not noise.
5. It asks the model: "given these findings, rank the likely causes." The model answers with an ordered list and the evidence it relies on.
6. The checking program verifies that every piece of evidence the model cited really exists and really points at that cause. A wrong
   or invented citation is removed or the whole answer is rejected.
7. The report says: "most likely a ranking change, medium confidence. This is a hypothesis, not a proven diagnosis", with the evidence
   attached. If the evidence is too thin, it says **"inconclusive"** instead of guessing.

The golden rule: the model suggests, code decides. A confident wrong answer is the worst outcome; "I can't tell" is acceptable when true.

### 0.3 Why we need an evaluation: the exam analogy
An AI agent that looks good in a demo may still be unreliable. So we grade it, like an exam:

| In the exam | In this project | What it is |
|---|---|---|
| Practice questions | **dev set**: 20 incidents | We run the agent on these again and again to find and fix problems. Looking at the answers is allowed. |
| The final exam | **held-out set**: 60 incidents the agent has never seen | Run **once**. This is the number we report. |
| The answer key, sealed | **truth files** | The real cause of each incident. The agent never sees them; only the grader does. |
| Handing in your paper | **the freeze** | Before the final exam we record exactly which code and settings are being tested and lock them. After that, nothing may change, so nobody can say we tuned the agent after seeing the exam. |
| The invigilator | **the guard** | A program that refuses to run the final exam if the paper was changed, the questions were changed, or it was already taken. |

The sets are fixed and fingerprinted (the "root hash" printed by the verify commands), so we can prove they were not altered.

### 0.4 A score alone means nothing: the baselines
If the agent scores 60%, is that good? You can only say by comparing it with simple alternatives on the **same** exam:
- **The rule-based baseline:** a plain program with fixed rules and no AI. It is the yardstick: does the AI add anything over plain rules?
- **The single prompt:** just give the model all the facts in one go and ask for the answer, with no checking around it.

What the other implementation of this project found (so, a result for its systems, not for this repository's agent): the single
prompt does **not** know when to say "I can't tell" (it abstained correctly in 30% of the cases where it should, against 80% for the
rule-based program). That is why this project lets code own the final verdict. For this repository's agent, the one comparison that
is planned is against the rule-based program's score on the same 60 fresh incidents.

### 0.5 How an answer is graded
- **Pass or fail per incident**, by that incident's own rule (for example: the top-ranked cause equals the true cause; for two-cause
  incidents, both are in the top 3; for "cannot be known" incidents, the right answer is "inconclusive").
- **Three layers**, because a wrong answer can have different roots: *retrieval* (did the search return useful past cases?), *reasoning*
  (were the explanation and citations backed by evidence?), and *final result* (is the answer right, honest, and within budget?).
- **The failure taxonomy:** every failed incident is sorted into a reason: search missed, evidence misread, wrong ranking, invalid
  output, unsupported claim, or budget exceeded. A program suggests the label and a person confirms it. This tells us not just *how
  often* the agent fails but *why*.
- **Honest uncertainty:** with 60 incidents, a result such as 0.60 really means "somewhere between about 0.48 and 0.72". Every
  percentage in the reports comes with such a range, and small differences are not claimed.

### 0.6 The commands, in plain words
| Command (short) | What it does | Needs the model? |
|---|---|---|
| `docker compose up --build -d` | starts the shop, the investigator and the viewer in containers (proves Docker works) | no |
| `tools/check_endpoints.py` | one tiny test call to each of the two upGrad services | yes |
| `rca build-corpus` | builds the searchable index over the past-incident records | embeddings only |
| `rca.harness.freeze --verify`, `rca.harness.fresh --verify` | proves the exam questions and answer key were not altered | no |
| `tools/eval_run.py --split dev` | runs the agent on the 20 practice incidents (repeatable) | yes |
| `tools/make_baseline_config.py` | writes the "paper to hand in": the exact code and settings to be tested | no |
| `git tag ...` | stamps that configuration and the exam set so they cannot be quietly replaced | no |
| `tools/eval_run.py --split heldout ...` | the **final exam**: 60 unseen incidents, once only | yes |
| `tools/paired_compare_submitted.py` | compares the agent with the rule-based program, incident by incident | no |
| `tools/taxonomy_counts.py` | sorts the failures into reasons | no |

### 0.7 What a good outcome looks like
It is not "the agent wins". A good submission shows a working system (code, Docker, traces), a measurement made fairly (frozen,
one run, a guard that enforces it), an honest comparison with simple alternatives, and a clear explanation of where and why the
agent fails. If the agent does not beat the rule-based program, saying so, with the reasons, is the correct result.

### 0.8 Where we are, and how to read the rest
As of 29 Nov 2026 the practice runs are done (10 of 20 passed on the last one), the configuration is frozen and the single final exam on
the 60 fresh incidents has been taken: the investigator passed 0.43, the rule-based baseline 0.73, so the baseline is better, mainly
because the investigator does not say "I can't tell" often enough. The full numbers are in `docs/EVALUATION_REPORT.md`. What is left: a
person confirms the failure labels, public trace links, the two rewritten reports and the demo update (section 14).

Reading order: this section; then 1 (the idea), 6 (the investigation step by step), 8 (the evaluation), 14 (what is left). Sections 2 to
5, 7 and 9 to 13 are reference. Section 15 explains the terms; section 16 says where each thing lives in the code. The change log
(`docs/CHANGES.md`) lists every change made to the repository and why.

---

## 1. The idea

An online shop's conversion rate drops. Many things can cause it: a ranking change, stock running out, a price or promo change, slow
search, a delivery-fee change, payment failures, or simply a change in who is visiting. An analyst normally digs through dashboards
for hours. This project builds an **investigator** that does the digging: it notices the drop, gathers evidence the way an analyst
would, names the likely cause, says how sure it is, cites its evidence, and says "I cannot tell" when it cannot.

Two design commitments follow from that goal:

1. **Honesty over answers.** A wrong confident answer is worse than "inconclusive". The system separates three things: *a drop is
   real* (a statistical re-test on fresh data), *a cause is likely* (a ranking, a hypothesis), and *a cause is established* (a validated
   claim backed by cited evidence). It reports the strongest one it can support, and no stronger.
2. **The model reads and writes; code checks and decides.** The language model is small (8 billion parameters, an 8,192-token window).
   It is used where language helps (ordering causes, wording a rationale) and is never trusted with facts: code computes every number,
   labels every signal, verifies every citation and enforces every limit.

Because the shop is simulated, the truth is known: the test harness injects a fault, sealed away from the investigator, and later
checks whether the investigator found it. That makes the quality measurable instead of anecdotal.

## 2. The constraints (Track B of the capstone)

| Constraint | How this project meets it |
|---|---|
| One hosted model, Qwen3-8B, no frontier model in the evaluated system | the only model in the investigator path is the upGrad-hosted Qwen3-8B (`src/rca/llm/`) |
| 8,192-token window, input plus output | prompts are capped (about 6,000 tokens) and output is at most 1,024 per call. The endpoint was probed on 28 Nov: 8,000 tokens in succeeded, 8,300 was rejected with HTTP 400; an output request above 1,024 was rejected by the gateway |
| At most 10 agent steps per query | one step is one model call, retries included. `CallBudget.limit` is 10 (it was 12; changed on 28 Nov, [CHANGES.md](CHANGES.md) entry 11). Tool calls (10 per investigation in the dev runs, up to 20 allowed) are counted and reported separately |
| Corpus of 500 to 2,000 documents | **not met: 473** (450 scripted incident records and 23 reference documents). The plan's 50 hand-written records were never supplied. Stated as a deviation, not hidden |
| 60 to 100 gold items, frozen before the system is run | 80 items (`eval/`) and 60 items (`eval_b/`), both frozen with hashed manifests; the guard refuses a run on a changed set |
| Streamlit front end | a read-only Streamlit viewer was added; approvals and review stay in the htmx console. Both are described in section 12 |
| Upgrad embeddings endpoint for RAG | the corpus index is built and queried with it (`RCA_EMBEDDER=remote`); hosted and local vectors were compared and agree (cosine 1.0 on two test texts, 29 Nov) |

What the small model cannot do shapes the design: it cannot do arithmetic reliably, it cannot be trusted to cite honestly, and (shown
in the other line's evaluation) it cannot say "I cannot tell" when it should. Section 8 shows how that is measured.

## 3. The system map

```
 shoppers (simulated) ──> SHOP (8100) ──publishes──> telemetry.db  (sessions, funnel stages, change log, price/stock history, text artifacts)
                            ^                              │ read-only
        OPERATOR: injects a fault, writes a sealed TRUTH   │
        (never visible to the investigator)                v
                                              DETECTOR (CUSUM monitors) ──alarm──> incident
                                                                                     │
                                  INVESTIGATOR (8200)  <── queue (30 s poll) ────────┘
                                   1 checklist: ordered, typed, read-only tool calls (10 in the dev runs; up to 20 allowed)
                                   2 labels: each signal supports / contradicts / neutral / unavailable (code)
                                   3 re-test: is the drop still there on fresh final data? (code)
                                   4 ranking: Qwen3-8B proposes an ordered list of causes with cited signals (model)
                                   5 gate: repair mix-ups, then validate every citation and confidence (code)
                                   6 hints: dated, pre-incident records from retrieval, marked "not evidence" (code + index)
                                   7 report: inconclusive hypothesis report, or human review, or "no confirmed drop"
                                                  │                                  │
                              htmx console (8200)  Streamlit viewer (8501)     Langfuse trace per investigation
```

Two programs, one database folder: the **shop** (the world, with the operator that injects faults) and the **investigator**
(detector, queue, agent, console). `rca start` launches both; Docker runs them as separate services.

## 4. The simulated world

The shop (`src/rca/shop`, `simulator`, `telemetry`; specification in `spec/shop.toml`) has a catalog seeded from public product and
query text (17.8% of products and 19.2% of queries come from the public ESCI and WANDS datasets, with licences in `THIRD_PARTY_NOTICES.md`;
the rest is generated), simulated shoppers with a daily rhythm, devices, categories and query types, and a funnel from search to purchase
(including a checkout-start stage). It publishes what a real shop would: sessions and funnel counts, a change log, price and stock
history, ranker configuration, latency, checkout diagnostics and some free-text artifacts (tickets, logs).

**Seven causes** are modelled (`spec/causes.toml`): `ranking`, `inventory`, `traffic_mix`, `price_promo`, `latency`, `delivery_fee`,
`payment_failure`. Each cause has the signals that would support or contradict it, and which of them are critical.

**The operator** injects a scenario (`rca inject CL-xx`; `--list` shows them) by changing the shop: a configuration change, a stock
change, a latency regression, and so on, usually together with decoys (harmless changes made at about the same time) and quirks.
It writes the true cause to a **sealed truth store** (`src/rca/truth`). The investigator packages never import it, tests enforce the
boundary, and published artifacts are scanned for words that would give an injection away. One thing to know: in the live demo the
operator publishes an *episode marker* so the queue starts promptly. This is a demo aid; the evaluation harness does not use it, it
builds the world and lets the real detector raise the alarm.

## 5. Detection

The detector (`src/rca/detector`) runs CUSUM monitors, one per slice: the whole shop, each device, each category, each query type and
the checkout-start stage. Thresholds were tuned on fault-free simulations (`docs/detector-tuning.md`) to keep false alarms low (a small
number per 12 fault-free weeks per monitor) while catching real drops in minutes. Statistics are computed on five-minute buckets that
become *final* only after sessions finish, so an alarm arrives some minutes after the fault starts; the investigation never starts
before a real alarm on final buckets. A provisional five-minute signal exists for the demo and is labelled provisional. The harness
records the **alert delay** per item (minutes from the fault onset to the first alarm) and whether the detector noticed at all; some
incidents are never detected, and that is counted, not hidden.

## 6. The investigation, step by step

Who decides what is the point, so each step says **code** or **model**.

1. **Queue and snapshot (code).** One worker claims a detector incident, pins the time, the specification and threshold versions and
   the budgets, and checkpoints, so a restart cannot duplicate work.
2. **Checklist (code).** `rca.agent.checklist` reads the runbooks and builds an ordered list of read-only tool calls with typed,
   validated arguments (13 tools exist, `spec/tools.toml`: KPI series, funnel comparison, segment breakdown, mix versus rate, change
   log, config diff, price and promo history, inventory, latency, replayed queries, document search, checkout diagnostics, text
   search). Identical calls are deduplicated. Results become stored **evidence records** with ids.
3. **Labels (code).** `rca.agent.labels` tests every signal against the thresholds and labels it `supports`, `contradicts`,
   `neutral` or `unavailable`, with the evidence id, time alignment and coverage. Missing data is `unavailable`, never zero.
4. **Re-test (code).** The primary drop is re-tested on fresh, final data after the trigger. The result is `confirmed`, `recovered`,
   `waiting`/`not_yet_confirmable` or `unavailable`. `recovered` means no confirmed drop and ends the line: no ranking is requested.
5. **Ranking (model).** Only for a confirmed drop. Qwen3-8B receives a compact table of the signals grouped by cause with their
   labels and evidence ids (untrusted text is marked as data, never as instructions) and returns strict JSON: abstain or an ordered
   list of candidates, each with a confidence, the signal ids it relies on, those it contradicts, and a rationale.
6. **Gate (code).** `repair_citations` first removes citations that code did not label `supports` for that cause (a mix-up) and sets
   the contradictions from the labels; **an invented signal id, an unknown cause or an invalid abstention is never repaired** and fails
   the ranking. Then `validate_ranking` checks every citation, every counter-evidence acknowledgment and the confidence rules:
   *High* needs at least two independent supporting signals, time alignment, no missing critical signal and no contradiction.
   A candidate left with no supporting signal is dropped. Every repair is logged (`ranking_repaired` event) and the raw proposal is kept.
   If the ranking still fails after one revision, the investigation goes to **human review**.
7. **Hints (code and index).** After a validated ranking, retrieval returns at most three dated, pre-incident records as *hints*.
8. **Report (code).** An *inconclusive hypothesis report* with the ranked hypotheses and their cited evidence, the re-test, the hints
   and the limitations ("a hypothesis, not a verified diagnosis"). A drop that recovered is reported as no confirmed drop.
   Remediation is a draft for an engineer; the investigator never executes a change.

Budgets: at most 10 model calls, 20 tool requests, five minutes of work (waiting for settled data does not count). Everything is
stored in an append-only event log (`investigator.db`) that the console and the Streamlit viewer read.

## 7. Retrieval (RAG)

The corpus (`corpus/`) holds 450 scripted incident records (generated deterministically from fact cards with a fixed seed, then
checked by an audit script) and 23 reference documents (runbooks, architecture notes, references derived from the specification).
`rca build-corpus` chunks the documents and builds a SQLite index: a keyword index (FTS5) and one 384-dimension vector per chunk. Search
is **hybrid** (keyword plus vector, merged by reciprocal-rank fusion with k=60) and fits the answer to a token budget. The vectors come from the upGrad
embeddings endpoint (`bge-small-en-v1.5`); the same model is pinned locally as an ONNX file for offline use, and the two agree (cosine
1.0 on a two-text check), so either builds an equal index. The index records which encoder built it.

Retrieval is deliberately kept outside the evidence chain: records are dated before the incident, are labelled hints, and the report
says historical references are not evidence about the current incident. A scripted corpus is a limitation and is stated as one.

## 8. How the system is evaluated

### 8.1 The gold sets
Synthetic, generated by a script from the specification, then frozen: a manifest records the hash of every file and a root hash, and
the guard recomputes them before every run.

| Set | Items | Split | Root hash | Use |
|---|---|---|---|---|
| `eval/` | 80 incidents | 20 dev, 60 held-out | `b942c929…` | dev is for tuning; held-out was spent on the other line's systems |
| `eval_b/` | 60 incidents | fresh seed, held-out | `6f96f300…` | the one held-out run of this line's investigator |

Each item has a **family** (`single_numeric`, `single_text`, `compound`, `outside`, `transient`, `missing`), an **expected outcome**
(`cause_list`, `inconclusive`, or `no_confirmed_drop`) and a **pass rule** (the top-1 cause is right; for two-cause items both causes
appear in the top 3; or the label itself). The *abstain families* (`outside`: the cause is not in the catalog; `transient`: the dip
recovers; `missing`: the critical evidence is blanked) have no knowable cause, so abstaining is the right answer. What a system may see
(`gold/`) is separated from what only the scorer reads (`truth/`, sealed).

### 8.2 Scoring
`spec/scoring_policy.toml` records every scoring decision (which items are excluded and why, how evidence-missing items pass, share
tolerances, what counts as a correct abstention). Its sha256 goes into every frozen run configuration, and a held-out run refuses a
different policy. Each item is scored by code: a pass or fail by its own rule, plus top-1 and top-3 hits, whether the abstention was
correct, **high-confidence-wrong** (a confident wrong cause, the costliest error), share error for two-cause items, whether the decisive
artifact was cited, tool calls, tokens, wall time and whether it stayed within the 10-step budget. Every rate comes with a 95%
bootstrap interval; with 60 items the intervals are wide and the reports say so.

### 8.3 The three layers
1. **Retrieval:** does search return the right past incidents? Precision, recall and MRR at 3 and 5, on 100 generated queries (50
   incidents, each as a structured and as a symptom query), against a chance baseline. Measured in the other line's work
   (`docs/EVAL_METRICS.md` section 2); not yet re-run for this line's index.
2. **Reasoning:** is the explanation faithful to its evidence? Citation validity (the id exists, numbers equal the evidence, the quote
   is verbatim), a rubric judged by a model with human agreement (kappa), and whether the labels are right. In the other line the model
   judge failed its calibration and is not used for any claim; for this line the plan reports citation validity and labels only.
3. **Final result:** outcome accuracy and pass rate, top-1/top-3, abstention precision and recall, high-confidence-wrong, share error,
   tool calls and tokens, against the baselines below.

### 8.4 What is compared with what
| System | Calls model? | Where it lives | Held-out result |
|---|---|---|---|
| Rule-based baseline | no (0 calls) | other line | pass 0.77 [0.65, 0.87] on its 60 held-out (`docs/EVAL_METRICS.md`); on `eval_b` 0.73 [0.62, 0.83] (`docs/review/results/fresh_rules_metrics.json`) |
| Single prompt (one call, three strategies) | yes | other line | pass 0.63 [0.52, 0.75]; abstention recall 0.30 against the rules' 0.80 |
| The other line's agent | yes | other line | pass 0.78 against the rules' 0.77, one item apart: level, not better; far safer than the single prompt where evidence is missing |
| **This line's investigator (`submitted`)** | yes | this repository | pass 0.43 [0.32, 0.55] on the 60 held-out incidents of `eval_b` (one run, 29 Nov); the baseline passes 0.73 [0.62, 0.83] on the same set; paired difference −0.30 [−0.43, −0.17], reading "rules better" (`docs/EVALUATION_REPORT.md`) |

The finding of the other line, which motivates the design here: a small model alone cannot abstain (30% against 80% for code), so code
must own the verdict. That is the same rule this line's gate enforces.

### 8.5 Freezing and the held-out rule
A tuned system is *frozen*: its configuration (here the git head, the hash of the `src/` tree, a hash of the corpus files, the call
budget, the scoring-policy hash and the eval set) is written to `docs/review/configs/submitted-frozen-v1.json` and committed, and a
tag records the config hash. The held-out guard then refuses to run unless the set is the tagged one, the policy and config match,
**`src/`, `spec/` and `corpus/` are unchanged and committed**, and no run exists yet (a lock file); a second run needs `--rerun`.
`submitted` is also barred from the first held-out set (`eval/`), which the other line already spent, so there is exactly one place it
can be scored: `eval_b`. Nobody who edits prompts or code reads `eval_b/truth/` or the gold answers.

### 8.6 Pre-registered decisions
`docs/review/EVAL_PLAN_THEIRS.md` fixes, before any held-out run, the primary metric (pass per item), the comparison (a paired
bootstrap against the Rule-based baseline's `eval_b` rows, with an exact McNemar test) and the reading: *supported* if the lower bound
of the 95% interval of the difference is above 0, *rules better* if the upper bound is below 0, otherwise *not supported*. A **strict
secondary row** counts an item with a model failure (endpoint down, call budget out, ranking rejected) as a fail even when the gold
answer was "inconclusive", because otherwise a dead endpoint would score as a correct abstention. The paired tool also refuses to compare
runs scored under different policies.

### 8.7 Known weaknesses of the evaluation (stated, not fixed)
- The Rule-based rows come from the other line's simulator and detector; this line's differ in details. The plan is to run the rules
  system here on dev and compare before trusting those rows (open, [CRITIC_SUBMISSION.md](review/CRITIC_SUBMISSION.md) finding 3.2).
- The scoring policy names some items of `eval/` (for example the evidence-missing ones); on `eval_b` those lenient routes do not
  apply, so evidence-missing items need an exact "inconclusive" for both systems.
- Sixty items give wide intervals; small differences will not be called.
- The dev set is 20 items; the numbers used for tuning are noisy and are labelled dev.

## 9. Failure taxonomy

Every failed item gets a **pre-label** from its trace, computed by code, and a person confirms or corrects it. Classes
(`src/rca/harness/taxonomy.py`): F1 wrong tool or plan, F2 misread evidence (the labeler), F2c context lost, F3 wrong ranking or
attribution, F4 invalid output, F5 unsupported claim, F6 budget or loop, F7 retrieval miss. They roll up to the four classes the
capstone asks for: **retrieval miss, reasoning error, tool-call error, hallucination**. This line's adapter now records what the
classifier reads: the tools called, the labels, the documents retrieved, whether the output was invalid and a `model_failure` flag.
Counts for this line come from `tools/taxonomy_counts.py` after the `eval_b` run and are not yet produced.

## 10. Guardrails

Present in this line: tool and document text is marked untrusted in every prompt; citations must resolve to stored evidence and
uncited causes are dropped; a failed ranking goes to a human instead of producing a claim; no repair is ever executed; secrets are
redacted in logs and traces; one request at a time to the shared endpoint; TLS verification stays on. **Missing:** a refusal policy,
personal-data handling and a prompt-injection test suite. The plan is an offline injection test (plant an instruction in a corpus
record and check that nothing but evidence ids reaches the report) and a hand count of how the follow-up path answers the 30 refusal
items in `eval/gold/`. Refusal and personal-data handling are stated as limitations.

## 11. Observability

`src/rca/obs` emits one **Langfuse** trace per investigation: root span `investigation`, a `tool:<name>` span per tool call, an
`llm:<purpose>` generation per model attempt with token counts, and an `event:<kind>` span per stored step. No keys and no prompt text
unless `RCA_TRACE_CONTENT=1`. A broken or unreachable Langfuse never fails an investigation. Langfuse has no public project page; a
**single trace is shared publicly** from its Share menu, and that URL (or a short link that redirects to it) is what the submission
links. Three demo traces were produced on 28 Nov from a test fixture; traces from real dev and `eval_b` runs are still to be produced.
Evaluation scores can be attached to traces with `RCA_TRACE_IDS_FILE` (a file of investigation-to-trace ids).

## 12. Deployment and front ends

`docker compose up --build -d` starts `init` (one-shot catalog and seven-day history), `shop` (8100), `investigator` (8200) and `ui`
(8501), all on 127.0.0.1, with a read-only root filesystem, dropped capabilities, a non-root user and no secret in the image. It was run
on 28 Nov: after one fix (an editable install, [CHANGES.md](CHANGES.md) entry 7) `init` completed, the shop was healthy and the
investigator answered. The `ui` service was added afterwards and has not been run in Docker yet.

Two front ends: the **htmx console** on 8200 (incidents, investigations with every tool result and event, the human-review and
retry controls) and the **Streamlit viewer** on 8501 (read-only: incidents, monitors, investigations, evidence, events).

## 13. History, and how to read the other line's results

The capstone started as one idea and became two implementations. The **other line** is a larger build: its own simulator, 13 tools, a
verdict engine in code, a rule-based baseline, a single-prompt baseline, an agent, a judge, guardrails, a 1,000-record audited corpus,
gold sets and a full evaluation with taxonomy pre-labels. The **submitted line** (this repository) is a teammate's implementation
whose strength is the investigator described in section 6 and whose gaps (no evaluation, tracing or Docker) were found by an audit
(`docs/review/GAPS.md`). Rather than rebuild, the missing parts were added here in small steps, with the harness and the frozen gold
sets imported so this investigator can be measured with the same ruler. Results of the other line stay labelled as results of the other
line wherever they appear in this repository. The log of what was changed here, and why, is [CHANGES.md](CHANGES.md); the dated
reasoning is [deviations.md](deviations.md).

Findings so far on this line's own dev run (20 incidents, synthetic, tuning only; not a held-out result): the first run exposed a
crash in the report step (fixed), and a pattern of rankings rejected by the validator because the small model cited real signals that
belonged to other causes (addressed by the repair, section 6). The numbers are in [CHANGES.md](CHANGES.md) as they are committed.

## 14. Status and what to do next

| # | Step | Where it runs | State |
|---|---|---|---|
| 1 | Dev run with the 10-call limit, hosted embeddings and the citation repair; commit its `metrics.json` | Mac (endpoints) | done: 10 of 20 passed |
| 2 | Run the Rule-based system on dev here and compare with the other line's dev numbers (validity of the paired rows) | cloud or Mac, no key | to do |
| 3 | Freeze: `tools/make_baseline_config.py --system submitted --eval-dir eval_b`, commit the config, tag `submitted-frozen-v1` and the set tags | Mac | done |
| 4 | **One** `eval_b` run of `submitted` with Langfuse on | Mac (endpoints), about 45 to 75 minutes | done: pass 0.43 |
| 5 | Paired comparison, taxonomy counts, reasoning and retrieval measurements done; a person confirming the pre-labels and the guardrail items still to do | Mac and a person | partly done |
| 6 | Public Langfuse trace links from real runs; screenshots | Mac, browser | to do |
| 7 | Evaluation report written (`docs/EVALUATION_REPORT.md`); its PDF and the 12-page technical report truthful to this repository; replace the old PDFs at the same paths | cloud | report written, PDFs to do |
| 8 | Demo update: re-record the scenes that show old numbers or the old call limit | person | to do after 4 |
| 9 | Pull request from `evals_langfuse_submission` to `main` | person | last |

Open problems worth knowing about, in order of cost: the corpus is 473 documents against the minimum of 500; no refusal, personal-data
or injection suite; the held-out comparison depends on rows from the other line's simulator (step 2); some tests fail on a clean
machine; the investigator stops at "not yet confirmable" when the re-test needs data that arrives later than the alert-time snapshot
the harness uses.

## 15. Glossary

- **Drop / cause / hypothesis / diagnosis:** a drop is a statistical fact; a cause is what made it happen; a hypothesis is a ranked
  guess; a diagnosis is a cause established by validated, cited evidence. This system produces the first and third only when supported.
- **Signal:** a named test of one cause (for example "the change log shows a ranker config change"); labelled supports, contradicts,
  neutral or unavailable.
- **Evidence record:** the stored output of one tool call, with an id such as `INV-1:E3`.
- **Re-test:** the check on fresh final data that the drop is still there.
- **Abstain / inconclusive:** the correct answer when the cause cannot be known; scored as such for the abstain families.
- **High-confidence-wrong:** a confident answer that is wrong; the error the design tries hardest to avoid.
- **Frozen / held-out:** frozen means the set or configuration can no longer change; held-out means it is used once for the final measure.
- **Pass:** an item passes under its own pass rule and the scoring policy.
- **Line:** one of the two implementations (section 13).

## 16. File map

| Need | Look at |
|---|---|
| The ranking and its gate | `src/rca/agent/model_ranker.py`, `ranking.py`, `labels.py`, `retest.py`, `runner.py` |
| The tool list and arguments | `spec/tools.toml`, `src/rca/tools/` |
| Causes and their signals | `spec/causes.toml`, `spec/incidents/checklist.toml` |
| Model limits and the call budget | `src/rca/core/constants.py`, `src/rca/llm/gateway.py`, `client.py` |
| The harness, scoring and taxonomy | `src/rca/harness/`, `spec/scoring_policy.toml` |
| This line's adapter to the harness | `src/rca/harness/systems/submitted.py` |
| Freezing and the held-out guard | `tools/make_baseline_config.py`, `src/rca/harness/guards.py` |
| The paired comparison | `tools/paired_compare_submitted.py` |
| Results and their labels | `docs/review/results/README.md`, `docs/EVAL_METRICS.md` |
| Every change and its reason | `docs/CHANGES.md`, `docs/deviations.md` |
