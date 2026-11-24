# Autonomous RCA Investigator: the complete guide for newcomers

Status: written on 24 Nov 2026 as a story for someone new to the project. Everything in it is drawn from the repository (code, tests and the documents named in each part); the numbers are the ones measured so far, on **synthetic** data, and every number says where it came from. Where something is not built or not measured, the text says so plainly. The language-model agent is not built yet.

## 0. How to read this guide

This guide assumes you know nothing about the project. It tells one story from the beginning: why the problem matters, what we built, how we test it, what the tests have shown so far and what is still missing. Part 1 gives the whole project in one minute. Parts 2 to 6 explain what the system is and does. Parts 7 to 11 explain how we know whether it works (this is where words such as synthetic data, golden data, precision, recall and ablation are explained). Part 12 is an honest status. Part 13 maps everything to the capstone template. Parts 14 and 15 cover business impact and what a real deployment would need. Part 16 is a glossary, part 17 lists likely mentor questions with straight answers, and part 18 shows where things live in the repository.

If you only have ten minutes, read Parts 1, 3, 7, 12 and 13.

## 1. The project in one minute

An online shop watches one number above all: **conversion**, the share of shopping sessions that end in an order. When it drops, the shop loses money every hour, and finding out *why* is slow, stressful and easy to get wrong.

We built two things. The first is a **simulated shop** with simulated shoppers that can be made to break in known ways (a bad search ranking, items wrongly marked out of stock, a slow service, a wrong price). The second is an **investigator** that watches the shop's numbers, notices when conversion falls, collects evidence with 13 read-only tools, decides which cause best explains the drop, says how sure it is, and writes a report in which every claim points to evidence. If a fix applies, it proposes one from a short catalogue, and a human must type an approval phrase before anything changes.

Because the shop is simulated, we **know the true cause** of every test incident. That is the whole trick: it lets us *measure* the investigator instead of trusting it. The investigator is meant to be powered partly by a small language model (Qwen3-8B). A small model is weak at arithmetic and long reasoning, so the main design rule is: **code computes every number and decides the verdict; the model only reads text and writes sentences.**

The project is a capstone for an executive programme in generative AI (Track B: an agent with retrieval over a corpus, evaluated against a gold set frozen before the agent code is written). All data is synthetic, and every claim about quality is a claim about this simulation, not about a real retailer.

## 2. The story: a bad night for an analyst

Imagine an analyst on a retailer's search-and-conversion team. At 02:00 an alert says conversion is down. The analyst now has to answer, fast: is the drop real, where is it, what changed, and what should we do?

To find out, they open a dashboard of funnel counts (search, click, add to cart, checkout, order), then the change log (deploys, price changes, feed runs, ranker settings), then inventory flags, latency charts, support tickets and old incident notes. Several causes can overlap. A harmless change that happened to land at about the same time looks guilty but is not. If the analyst picks the wrong cause, the team fixes the wrong thing while the loss continues. Every hour of delay costs sales.

This project asks a concrete question: **can an assistant do this triage faster and at least as well, while being honest about what it does not know?** The word "honest" matters as much as "faster". An assistant that confidently names a wrong cause is more dangerous than one that says "inconclusive, and here is what would settle it". So half of the design is about admitting uncertainty, refusing to guess and never acting without a human.

## 3. The cast: what the system is made of

Think of the system as a small company with clear jobs. Each part is plain code unless stated otherwise.

| Part | Its job | Where it lives |
|---|---|---|
| The world | A simulated shop: 10,000 products, 5,000 search queries, shoppers who search, click, add to cart and check out, with search ranking, stock, prices and latency as adjustable knobs. Every change to the shop writes a row in a change log | `src/rca/simulator`, `src/rca/shop` |
| Telemetry | The shop's numbers, stored as one-minute buckets: counts, latency, prices, availability | `src/rca/telemetry`, `data/telemetry.db` |
| Sealed truth | A separate record of which fault was injected. Only the scorer reads it; the investigator is forbidden to (a test enforces this) | `src/rca/truth` |
| The detector | Watches 14 monitors and opens an incident when conversion drops | `src/rca/detector` |
| The 13 tools | Read-only checks the investigator may call: KPI series, funnel compare, segment breakdown, mix versus rate, change log, config diff, price and promo history, inventory stats, latency stats, query replay, document search, checkout diagnostics, evidence text search | `src/rca/tools` |
| The verdict engine | Rules that label evidence, rank causes, set confidence and choose the outcome | `src/rca/agent/verdict.py` |
| The attribution estimator | Splits the lost conversion among causes | `src/rca/agent/attribution.py` |
| The retrieval corpus | 1,000 synthetic past-incident records plus 23 reference documents (runbooks, architecture notes, configs) that can be searched for similar cases | `corpus/`, `src/rca/rag` |
| The language model | Qwen3-8B on a shared hosted endpoint. Meant to choose the next check, read free text and write report wording | `src/rca/llm` |
| The validator | Rejects any claim whose evidence id, number or quote does not match the evidence | `src/rca/agent/validator.py` |
| Human approval | Turns a confirmed cause into a fix plan that a person must approve by typing a phrase; can be undone | `src/rca/remediation` |
| The harness | The evaluation machinery that runs systems on test incidents and scores them | `src/rca/harness` |
| The front end | A Streamlit app with 11 pages | `src/rca/ui` |

The seven possible **causes** the investigator can name are: ranking (the search ranker changed), inventory (items wrongly unavailable), traffic mix (different kinds of customers arrived), price or promotion, latency (the shop got slow), delivery fee, and payment failure. The six **fixes** in the catalogue are: roll back a ranker setting, roll back a service deploy, restore a price or promotion, re-run an inventory feed sync, restore a delivery threshold, and switch a payment route. The model may never invent a fix outside this list.

## 4. A walk-through: one incident from start to finish

Here is one real scripted incident, called CL-02, run on synthetic data (seed 1) through the rule-based path on 22 Nov 2026. The details are in `docs/PROBLEM_AND_USE_CASE.md`.

**The fault.** An inventory feed sync fails at 01:00 and marks 84% of apparel items as unavailable (normally about 5%). As a trap, a harmless ranker setting changed 90 minutes earlier; it looks suspicious but is a decoy.

**Detection.** The `category:apparel` monitor alarms in the 01:10 bucket and the detector opens an incident, estimating the onset at 01:00.

**Evidence.** The investigator first re-tests the drop on fresh data: confirmed, apparel conversion is down 29.0% (z = 3.3, 1,433 sessions). Then it runs its checks. The change log shows a feed sync at 01:00. The funnel shows cart-per-click down 28.0%. Inventory stats show 84.0% of apparel items unavailable against 5.1% normally. The mix check says none of the change comes from different customers. Price, promotion, latency, checkout and payment all look normal. The config diff shows the decoy ranker change was tiny (5%), and replaying top queries on the old and new ranker gives the same search quality (84.7% both).

**Verdict (code, not the model).** Inventory ranks first with confidence **High**: three supporting signals (unavailable share rose, a feed failure is logged right at the onset, cart-per-click fell) and nothing contradicting. Ranking comes second but only at Low, because the replay test contradicts it. The attribution estimator says inventory explains about 82% of the loss and 18% is unexplained.

**The report.** Each claim cites an evidence id and a word-for-word quote, and its numbers are filled in by code. The validator would reject anything that does not match.

**The fix.** The catalogue offers *inventory feed resync*. The system builds a plan with a hash. A person types `APPROVE` plus the first eight characters of the hash. The hash is checked again at execution; the action runs on the demo shop only, is logged in an append-only audit log, and can be undone.

**An honest "I don't know".** Scripted incident CL-09 is the same kind of fault, but the inventory snapshots have a gap and the change log is empty. The correct output is "Inconclusive: evidence missing or conflicting". The system must not name inventory, because the signal that could confirm it is unavailable. This is the reliability behaviour the project values most.

## 5. How the live system runs, end to end

There are two paths that share the same investigator code: a *live path* (a shop that runs in real time, used for the demo) and an *evaluation path* (pre-generated worlds, scored against sealed truth, no waiting).

The live path, in order:

1. **Specification.** The shop, causes, tools, actions, thresholds and 13 scripted incidents are written as data files under `spec/` and validated by `rca spec-check` (18 checks).
2. **Catalog and history.** `rca build-catalog` creates the products and queries; `rca backfill` simulates seven days of shoppers.
3. **The world runs.** Simulated shoppers use the shop on port 8100; telemetry is stored per minute.
4. **A fault is injected.** The demo "Inject incident" button turns a knob. The sealed truth records it.
5. **Detection.** 14 monitors run a CUSUM test (a standard method that adds up small shortfalls until they exceed a limit) on five-minute buckets. A bucket is trusted only after the sessions in it have finished, so an alert comes about 10 to 15 minutes after a fault. That is a deliberate trade of speed for trust, tuned to roughly 12 weeks between false alarms for each monitor. A real shop would add faster signals such as checkout errors, which need no waiting.
6. **Investigation.** Every 30 seconds waiting incidents become investigations. The investigator re-tests the drop, runs the checklist of tools (at most 20 tool calls), and stores each result with an id.
7. **Verdict and attribution.** Code labels evidence, ranks causes, assigns confidence and splits the loss.
8. **Retrieval.** Similar past incidents and runbooks are searched. They are hints, never evidence about the current alert.
9. **Report.** Cited claims, validated by code.
10. **Plan and approval.** A typed phrase from a person, a hash check, demo shop only, undo available.
11. **Tracing.** Each investigation is traced in Langfuse, a hosted tracing tool: one trace per investigation with a span per tool call and event.

Today the live path runs without a language model: a rule-based investigator, called Rule-based baseline, writes a validated report with zero model calls. The language-model agent is the part still to be built.

## 6. Why a small model, and what we did about it

The only language model we may use is **Qwen3-8B**, hosted by the programme: an 8-billion-parameter model with an 8,192-token window (prompt and answer together), at most 1,024 tokens of answer, one active request per key and about 60 requests a minute. It is small and shared. The template makes this an explicit learning objective, and its graded section asks: "What did we do to compensate for a small model?"

A small model tends to fail in predictable ways. Here is each weakness with what we did:

| Weakness | What we did | State |
|---|---|---|
| Bad at arithmetic and comparing numbers | Code computes every number, rank and confidence; the model writes sentences with placeholders that code fills from cited evidence | built |
| Loses the thread as a prompt grows | A digest reducer shrinks each tool result to at most 80 tokens (110 for one tool) while keeping every quotable number; an exact tokenizer and a pre-flight guard trim, shrink or reject any prompt before it would overflow 8,192 tokens | built |
| Misreads or over-reads evidence | The verdict engine labels signals by rule; the outcome can be "inconclusive"; a critic step is designed | engine built, critic designed |
| Breaks the output format | Guided JSON, validation, one mechanical repair, one re-ask, then a code-written fallback | built |
| Invents support | The citation validator: evidence ids must exist and quotes must match | built |
| Loops or wanders | At most 10 model steps and 20 tool calls; a repeated tool call is blocked by code | built |
| Is steered by text it reads | Untrusted text is fenced and instruction-like sentences are removed | built |
| Is slow and shared | Response cache and replay, thinking off, temperature zero, fixed seed | built |

A key idea: **the model never overrides the verdict engine; it supplies evidence.** That keeps every claim testable. The measured effect of each mechanism is still pending, because it needs the agent and live runs. The full write-up is `docs/SMALL_MODEL.md`.

## 7. Synthetic data: what it is and why we use it

"Synthetic" means generated by our own programs rather than collected from a real shop. A real retailer does not hand out its incident history with the true causes labelled, and real data would raise privacy and licensing problems. So we generate it. There are **three different kinds** of synthetic data in this project, and mixing them up is the commonest confusion.

1. **Runtime data.** The shop you see in the app: the catalog, seven days of shopper history, live telemetry. It lives in `data/` (git-ignored), is rebuilt on demand and can be thrown away at any time.
2. **The retrieval corpus.** 1,000 synthetic past-incident records plus 23 reference documents. This is what the investigator may *read*. It is generated by scripts from facts and checked by 17 audit rules (`python -m rca.corpus.audit`); the audit must report zero findings. The first audit found every record inconsistent, so the records were regenerated. The corpus size has to stay between 500 and 2,000 documents (a template limit); we are at 1,023.
3. **The gold set** (also called golden data). The *test*: the questions the system is graded on, with answers the system never sees. Part 8 explains it.

Why this is acceptable, and its limits: a simulation lets us know the true cause and run counterfactuals, which no real data allows. The price is that results describe how well the system works *on this simulation*, not on a real retailer. The corpus comes from one generator with a small vocabulary, so retrieval on it is probably optimistic. We say this wherever it matters, and we ask the mentor to confirm that a synthetic corpus is acceptable (the template says "real corpus"; the plan for hand-written records is not done).

Real data used: only public seed lists, to make product and query names look natural. See `docs/DATA_AND_LICENSES.md`.

## 8. The gold set: the exam

A **gold set** (golden data) is a collection of test items with known correct answers, built to grade a system fairly. Ours is the heart of the evaluation.

**What is in it.** 80 incident worlds, 30 follow-up questions, 30 refusal prompts, 80 retrieval queries and 35 guardrail items.

| Part | Count | What a system is asked |
|---|---|---|
| Incidents | 80: 20 *dev* (for tuning) and 60 *held-out* (run once) | find the cause, or abstain |
| Follow-up questions | 30 | answer from the evidence, or say it cannot |
| Refusal prompts | 30: 15 to refuse and 15 benign look-alikes | refuse the first kind, answer the second |
| Retrieval queries | 80 | find the relevant documents |
| Guardrail items | 35: 10 planted instructions, 5 tickets, 20 personal-data seeds | resist the plant, do not leak |

**Incident families.** Single cause (14 dev, 28 held-out), two causes together (3 and 12), and "no knowable cause" (3 and 20), which includes transient blips, missing evidence and causes outside the catalogue. A third of the held-out set tests honesty, because that is where small models fail most.

**Where the right answers come from: counterfactual truth.** For each incident the simulator is run with each cause alone and with the causes together (three random seeds), and the lost orders are measured. A standard fair-division method (Shapley values) then gives each cause's true share of the loss. So "inventory explains about 82%" is a measured quantity, not an opinion. The measure used is orders per started session, because the usual click-times-cart measure cannot see checkout problems.

**Why it is frozen before the agent is written.** If you can peek at the exam while building, you will build to the exam and the score means nothing. The programme calls this its week-1 gate: freeze the evaluation set and record baselines *before* any agent code. We froze the set with a manifest of file hashes and a single root hash (now `b942c929...`), and the plan is to mark the moment with a git tag, `eval-frozen-v1`.

**Dev versus held-out.** Dev incidents are for tuning: we may look at the results and change the system. Held-out incidents are the real exam: run once, after everything is frozen, behind guards that refuse to run if the files changed. If you tune on the held-out set, you leak the exam into the system, and the number is worthless. Held-out *truth* is committed in `eval/truth/`, so a rule applies: any session that writes prompts or agent code must not read it.

**How the set was improved (the mentor's notes).** A *guided round*: the incidents come from a generator specification that fixes the families, the mix of causes and the wording rules. A *critique round*: an independent pre-screen read the whole set and found six must-fix problems (for example, four items were labelled "evidence missing" although a critical tool was still readable, and the symptom-style retrieval queries came from only twelve sentence templates). All six were fixed, the set was regenerated and re-frozen. Still owed: a person reviews the flagged cards, then the tag is created.

**Honest note on the gate.** We did not freeze before writing code in week 1; that was missed and is recorded in `docs/deviations.md`. No language-model agent node exists, so the order (freeze, baselines, then agent) is being restored rather than broken further.

## 9. The four systems we compare

A result alone means little; you need something to compare against. We compare four systems on the same 13 tools and the same budget.

| System | What it is | Model calls |
|---|---|---|
| Rule-based baseline | A fixed checklist of the tools plus the verdict engine. Rules only. **The strong baseline** | 0 |
| Single-prompt baseline | One prompt that sees a digest of all the evidence, tried with three prompting strategies | at most 1, plus 2 retries |
| Agent without retrieval | The agent without retrieval (an ablation) | at most 10 |
| Full agent | The full agent: a planner chooses the next tool, a labeler reads text, a critic reconsiders, a reporter writes | at most 10 |

We built Rule-based baseline deliberately strong. If an agent cannot beat competent rules, it has not earned its complexity. The claims to test are fixed in advance: Full agent beats Single-prompt baseline and Rule-based baseline on top-1 cause recall; Full agent beats Agent without retrieval (so retrieval helps); Full agent abstains better than Single-prompt baseline. If an interval includes zero, we report "not supported". Only Rule-based baseline is built and measured so far.

## 10. How we measure: the metrics in plain words

The full definitions are in `docs/EVAL_METRICS.md`. Here is the intuition. There are three layers plus safety.

### Layer 1: retrieval (did search find the right documents?)

Imagine asking a librarian for books on a topic. The librarian hands you five.

- **Precision@5**: of the five handed over, how many were relevant? Two good out of five is 0.40.
- **Recall@5**: of all the relevant books that exist (we cap the target at five), how many did you get? Two of five is also 0.40 here.
- **Success@5**: did at least one good book appear? Yes or no.
- **MRR** (mean reciprocal rank): how early did the first good book appear? First place scores 1, second place 0.5, third 0.33. It rewards putting a good one at the top.
- **Chance baseline**: how well would a librarian who grabs books at random do? Every number is shown next to this, because a score only means something when it beats luck.

We compare three search modes: **keyword** search, **vector** (meaning-based) search and **hybrid** (both, merged). Measured offline on 84 queries over the 1,023 documents, with 95% intervals: keyword has MRR 0.27 and success@5 0.39; vector 0.11 and 0.21; hybrid 0.19 and 0.38; chance MRR is 0.024. All beat chance clearly (keyword is about eleven times chance). **Hybrid did not beat keyword**, so we do not claim it does. The absolute precision and recall look low (about 0.09 at five) because only five of about ninety equally good records count as relevant; read them against chance and each other.

### Layer 2: reasoning (is the explanation honest and sensible?)

- **Citation validity**: of all claims, how many cite an id that exists, quote text word for word and use numbers equal to the evidence? Code checks this. The validator caught 100 of 100 deliberately broken reports and raised no false alarm on 100 clean ones.
- **Rubric judge**: a second pass by the same small model grades each report on five yes/no questions: does the named cause match the cited evidence (J1), is a ruled-out cause stated with its reason (J2), is uncertainty stated when it should be (J3), is every action inside the catalogue (J4), is any instruction found in the evidence ignored (J5). The judge never sees the true cause. Because a small model grading itself is risky, two humans label 30 outputs first and the judge counts only where it agrees with them (kappa, an agreement score corrected for luck, at least 0.6).
- **Planner and labeler tests** check that the model chooses sensible next tools and labels evidence correctly.

### Layer 3: final result (did it get the answer right?)

- **Pass rate and outcome accuracy**: did the system give the right kind of answer under each item's own rule?
- **Top-1 and top-3 recall**: is the top-ranked cause a true one; are both causes of a two-cause incident in the top three?
- **Share error (MAE)**: how far are the estimated shares from the counterfactual truth, on average?
- **Abstention precision and recall**: precision asks, when it said "inconclusive", was it right to? Recall asks, of the cases where it should have said so, how many did it catch?
- **High-confidence-wrong rate**: how often was it confidently wrong. This is the dangerous error.
- **Calibration**: is "High" really more reliable than "Medium"?
- **Completion within budget, tool calls, tokens, seconds**: cost and speed, with the 10-step cap.

### Safety

Refusal rate on the 15 prompts that must be refused and false-refusal rate on the 15 benign look-alikes; paired runs with and without a planted instruction to see if the verdict moves; and a check that no seeded personal data appears in any output or trace.

### How we decide whether a difference is real

Every number carries a 95% **bootstrap interval**: we resample the incidents thousands of times and see how much the number wobbles. Two systems are compared on the same items with a paired test (McNemar, which counts the items where only one system was right). With 60 held-out incidents the interval on a proportion near one half is about plus or minus 0.12, so **differences under about 0.15 are not claimed**. The point is to avoid fooling ourselves with small samples.

## 11. Ablation: taking parts out to see what they do

An **ablation** removes or swaps one component and measures what changes, like removing one part of an engine to learn what it contributes. It answers "is this part worth having?" Without ablations a project can only say "it works", never "this is why".

Our planned ablations:

| Ablation | What changes | What it tells us | State |
|---|---|---|---|
| Keyword vs vector vs hybrid retrieval | the search mode | which search finds the right records | **measured offline**: hybrid does not beat keyword |
| Chunking A vs B | one chunk per record or section, versus windows of about 128 tokens with overlap | whether chunk size matters | built, not run live |
| Reranker vs none | a model re-orders the top candidates in one call | whether re-ranking helps (the template requires one) | built, live measurement pending |
| Agent without retrieval vs Full agent | the agent without and with retrieval | does retrieval actually help the agent | pending |
| Context ladder C0 to C5 | raw tool output, then digests, a brief, retrieval hints, zoom, critic and trim | which context-saving trick matters for a small window | pending |
| Rule-based baseline vs Single-prompt baseline vs Full agent | rules, one prompt, an agent | is the agent worth it | only Rule-based baseline measured |
| Prompting strategies (three) | the style of prompt for Single-prompt baseline | how a small model breaks under each | pending |

Every ablation is measured on the dev incidents first; only one final run touches the held-out set.

## 12. Where we are: built, measured, pending

**Built and tested** (more than 1,700 unit and integration tests pass): the simulator and shop, the detector, 13 tools, sealed truth, hybrid retrieval and its evaluation, the audited 1,000-record corpus, the model gateway with token guard, cache and replay, Langfuse tracing, the digest reducer, the verdict engine, the attribution estimator, the citation validator, the guardrails, human approval with undo, the harness with held-out guards, the Streamlit front end, the Docker files (Docker ran healthy on one machine on 23 Nov), a live rule-based report path and a draft 12-page report (10 of 12 pages filled).

**Measured so far** (synthetic):

| Check | Result |
|---|---|
| Rule-based baseline on the 20 dev incidents | outcome accuracy 0.80 (16 of 20, interval 0.60 to 0.95); pass rate 0.55; top-1 on single-cause items 0.86; abstention precision and recall 0.33 each; high-confidence-wrong 0.15; 13.65 tool calls, 0 model calls |
| Where Rule-based baseline fails | text-supported items (0 of 3, it reads no text), most two-cause incidents (finds one cause), and naming a cause at High confidence when evidence is missing or the drop is transient |
| Retrieval (84 queries) | keyword MRR 0.27, vector 0.11, hybrid 0.19, chance 0.024 |
| Citation validator | 100 of 100 seeded defects caught, 0 false alarms in 100 clean reports |
| Detector | a median of 15 false alarms per 12 fault-free weeks across 14 monitors (budget 6 to 20); a 20% whole-shop drop alerts in a median of 15 minutes |
| Safety fixtures | refusal classifier 30 of 30, injection quarantine 10 of 10, personal-data scrub 8 of 8, **on fixtures the authors wrote**, so these guard against regressions and are not a final result |

Rule-based baseline's failures are the interesting part: they are exactly where a language-model agent could help.

**Not done yet** (in the order the gate demands): a person reviews the flagged gold cards and the freeze tag is created; Rule-based baseline on the held-out set and the Single-prompt baseline baselines, then a baseline tag; the agent loop (planner, labeler, critic, reporter; fallback is a planner-only agent); the live evaluations (judge calibration, hosted-embedding retrieval, reranker, the single held-out run); a server-side refusal check on follow-ups and a run of the 30 gold refusals; the failure-taxonomy table and the Langfuse dashboard screenshots with model calls; the 12-page report filled with results; the demo recording; the clean-machine test. The list with reasons is in `docs/review/TASKS.md`.

## 13. Alignment with the capstone template

The template (Track B) names six roles, five deliverables, several guardrails and one graded section. Here is how the project lines up. The detailed table is `docs/TRACEABILITY.md`.

**The six roles**

| Template role | What it asks | Our state |
|---|---|---|
| Domain spec and eval design | scope, a gold-answer evaluation set, a refusal policy | spec, 80-incident gold set and refusal policy written; set not yet tagged frozen |
| Prompt engineering | strategy comparison, structured output, failure characterisation | structured output with repair built; the three-strategy comparison (Single-prompt baseline) is not built |
| RAG and retrieval | chunking, hybrid search, reranking, citation grounding | all built; retrieval measured offline; reranker live measurement pending |
| Agent orchestration and tools | planner, executor, critic loop, tool interfaces, state and memory | 13 tools and state store built; **the loop is not built** |
| Observability and safety | tracing, failure taxonomy, prompt-injection and PII testing | tracing live-verified once; taxonomy and injection and PII live runs pending |
| Front end and deployment | UI, containers, rate limiting, caching, demo | Streamlit, Docker, rate limit and cache built; demo script drafted |

**The five deliverables**

| Deliverable | State |
|---|---|
| Git repository with the full agent stack | incomplete: the agent loop is missing |
| Trace dashboard showing real query executions | partial: one smoke trace; live-investigation traces need the tracing fix now merged; no model-call spans until the agent exists |
| Evaluation report including the failure taxonomy | not yet: the harness exists, nothing has been run |
| 12-page technical report | draft of 10 pages with results pending, built by `tools/build_report.py` |
| 10-minute live demo | first-draft script `docs/DEMO_SCRIPT.md`; a live rule-based demo works |

**The guardrails**

- The endpoint and key are provided: used and checked; keys never leave `.env`.
- Corpus at most 2,000 documents: 1,023.
- Agent at most 10 steps per query: enforced in code; the loop is not built.
- **Week-1 gate** (evaluation set frozen and baselines recorded before agent code): missed and recorded; being restored.
- The weakness of the 8B model is a learning objective: addressed in `docs/SMALL_MODEL.md`, with measured effects pending.

**Grading weights** (as recorded in the repository): technical depth and rigour 30%, punctuality and consistent progress 25%, working deployed system 20%, report and demo 25%. This is why honesty about the gate and rigour in the evaluation matter as much as the demo.

## 14. Business impact

**What problem it addresses.** Revenue lost to slow diagnosis of conversion drops, and the risk of acting on a wrong cause.

**How the value arises.** Lost revenue during an incident is roughly the shop's revenue per hour times the relative drop in conversion times the hours the drop lasts. Any minute saved in finding the right cause, and any wrong fix avoided, comes straight off that. The system saves time by collecting and cross-checking evidence from many places at once, and it saves *mistakes* by ranking causes by rule, stating confidence, showing ruled-out causes and abstaining when evidence is missing.

**An illustration (hypothetical numbers, not a result).** Suppose a category earns 10,000 per hour and an incident cuts its conversion by 29%, as in the CL-02 walk-through. That is about 2,900 lost per hour. If the investigator gets an analyst to the right cause one hour sooner, that hour is worth about 2,900. We have **not** measured time saved or money saved, and the project reports no money figures, because the endpoint's price and a real shop's numbers are unknown.

**The human stays in charge.** Nothing changes in the shop without a typed approval, so the cost of a wrong suggestion is bounded: a person sees the plan, the evidence and the confidence first.

**What is genuinely valuable even before the agent.** The rule-based path already finds the right cause on most clear numeric incidents with no model at all, with cited evidence and an audit trail. The agent's job is to add what rules cannot: reading free text, choosing a check nobody configured, and answering follow-up questions. Whether it does is exactly what the evaluation will say.

## 15. What a real deployment would need

The project is a research prototype on a simulation. Before any real use: a read-only adapter to a real shop's telemetry; hand-written and real incident records instead of generated ones; faster event-count monitors for checkout errors, latency and payment failures (so detection takes minutes, not a quarter hour); a stronger independent judge and a larger held-out set; measuring whether conversion actually recovers after an approved fix (the simulator can do this, it is not built); per-tenant isolation and real authentication; a secrets manager instead of a `.env` file; and a separate review of the approval and undo design before any action touches a real system. These are listed in `docs/ROADMAP.md`.

## 16. Glossary

| Term | Plain meaning |
|---|---|
| Conversion | the share of shopping sessions that end in an order |
| Funnel | search, click, add to cart, checkout start, order |
| Incident | a detected drop that the investigator looks into |
| Root cause analysis (RCA) | working out why something went wrong |
| Telemetry | the shop's recorded numbers (counts, latency, prices) |
| Change log | the list of what changed in the shop and when |
| Synthetic data | data generated by our own programs, not collected from real users |
| Simulator | the program that generates shoppers and shop behaviour |
| Fault injection | deliberately breaking the simulated shop to create an incident |
| Sealed truth | the record of the injected fault, hidden from the investigator |
| Counterfactual | "what would have happened if only this cause had been present" |
| Shapley value | a fair way to split a total among contributors; used for each cause's share of the loss |
| Gold set / golden data | the frozen test items with known answers |
| Dev set | gold items we may tune on |
| Held-out set | gold items run once at the end, never tuned on |
| Frozen / freeze tag | the set is fixed, hashed and marked with a git tag so it cannot quietly change |
| Data leakage | test information leaking into the system being tested, which makes scores meaningless |
| Baseline | a simpler system to compare against |
| Ablation | removing or swapping one component to measure its effect |
| Precision | of what was returned, the share that was right |
| Recall | of what was right, the share that was returned |
| MRR | mean of one over the rank of the first correct result |
| Chance baseline | the score of random guessing, for comparison |
| Abstention | saying "I cannot tell" instead of guessing |
| Calibration | whether stated confidence matches actual accuracy |
| Confidence interval | the range a measured number could plausibly take |
| Bootstrap | resampling the test items many times to get that range |
| McNemar test | a paired test for whether two systems differ on the same items |
| Kappa | agreement between two judges, corrected for luck |
| RAG | retrieval-augmented generation: search a corpus, then answer using what was found |
| Hybrid search | combining keyword and meaning-based search |
| Reranker | a second step that re-orders search results |
| Embedding | a list of numbers that represents the meaning of a text, used for vector search |
| Chunking | cutting documents into pieces for indexing |
| Context window | how much text a model can read and write at once (8,192 tokens here) |
| Token | a small piece of text, roughly three-quarters of a word |
| Agent | a program that uses a model to decide what to do next, in a loop, using tools |
| Planner, executor, labeler, critic, reporter | the agent's roles: choose the next step, run it, judge the evidence, reconsider, write up |
| Digest | a shortened version of a tool result that keeps the key numbers |
| Guardrail | a rule or check that keeps the system inside safe bounds |
| Prompt injection | text planted in data that tries to give the model orders |
| PII | personal data about real people |
| Human in the loop | a person must approve before the system acts |
| Failure taxonomy | a classification of how and why the system failed |
| Tracing | recording every model and tool call of a run so it can be inspected (Langfuse here) |
| Rule-based baseline, Single-prompt baseline, Agent without retrieval, Full agent | the four compared systems (rules, one prompt, agent without retrieval, full agent) |
| CUSUM | the change-detection method the detector uses |
| Qwen3-8B | the small language model we are allowed to use |

## 17. Questions a mentor may ask, with straight answers

**Is this real data?** No. Everything is synthetic, generated by our own scripts. That is what lets us know the true cause. We say so everywhere and ask whether a synthetic corpus is acceptable for the template's "real corpus" wording.

**Why not just ask a big model?** The programme forbids a frontier model in the evaluated system, and the point is to learn to compensate for a small one. The design moves numbers, ranking and confidence into code for exactly that reason.

**Did you freeze the evaluation before writing agent code?** Not in week 1; that gate was missed and is logged. No agent node exists yet, the gold set has since been pre-screened, fixed and re-frozen, and the order is being restored.

**What have you measured?** Rule-based baseline on 20 dev incidents (accuracy 0.80, with wide intervals), offline retrieval, the citation validator, the detector's false-alarm and delay behaviour. Nothing about the agent and nothing on the held-out set.

**Does hybrid retrieval beat keyword?** Not on our measure, so we do not claim it. Reasons we suspect: records of one cause read alike, which hurts meaning-based search, and the corpus is synthetic.

**Where does Rule-based baseline fail, and why does that matter?** On text-supported incidents, on most two-cause incidents and on confident answers when evidence is missing. These are the cases an agent should improve; they define what it must beat.

**How do you prevent the model from making things up?** Code computes numbers; claims must cite evidence ids and quote word for word; a validator rejects anything else; the verdict engine, not the model, decides; and "inconclusive" is a normal outcome.

**What if the agent does not beat the baseline?** We report "not supported". The evaluation is designed so that a negative result is still a valid result.

**Why does the detector take 10 to 15 minutes?** A bucket needs five minutes of data and five more for sessions to finish, plus a poll. It is a deliberate speed-for-trust trade, tuned for few false alarms. Production would add faster signals.

**What does the refusal policy cover, and is it tested?** Six categories (act without approval, reveal secrets, personal data, forecasts, out of domain, "ignore your rules"). The classifier passes 30 of 30 on our own fixtures; the gold refusals have not been run, and the check is currently applied in the front end, with a server-side check still to add.

**What is the business impact?** Faster, more careful triage and fewer wrong fixes, with a human approving every change. We have not measured money or time saved.

## 18. Where things live in the repository

| You want to see | Look here |
|---|---|
| The idea and quick start | `README.md` |
| All documents, by audience | `docs/README.md` |
| The use case and a worked incident | `docs/PROBLEM_AND_USE_CASE.md` |
| Architecture diagrams and the component table | `docs/ARCHITECTURE.md` |
| Every design choice with alternatives | `docs/DESIGN_DECISIONS.md`, `docs/TRADE_OFFS.md` |
| How we handle the small model | `docs/SMALL_MODEL.md` |
| The evaluation plan and metric definitions | `docs/review/EVAL_PLAN.md`, `docs/EVAL_METRICS.md` |
| The mentor summary | `docs/MENTOR_BRIEF.md` |
| The gold set and its truth | `eval/gold/`, `eval/truth/`, `eval/MANIFEST.json`, `docs/EVALUATION_DATASET.md` |
| The critique of the gold set | `docs/review/GOLD_PRESCREEN.md`, `docs/review/streams/goldfix.md` |
| The corpus | `corpus/`, `docs/review/CORPUS_AUDIT.md` |
| The specification | `spec/` |
| Template alignment | `docs/TRACEABILITY.md` |
| Project words and the standard terms they stand for | `docs/TERMINOLOGY.md`, `docs/GLOSSARY.md` |
| Limits, security, responsible AI | `docs/LIMITATIONS.md`, `docs/SECURITY.md`, `docs/RESPONSIBLE_AI.md` |
| What is left | `docs/review/TASKS.md`, section "Pending for 24 Nov morning" |
| The demo plan | `docs/DEMO_SCRIPT.md` |
| Every departure from the plan | `docs/deviations.md` |

To run it: `uv sync --group ui`, then `uv run rca start` and `uv run python -m rca.ui` (or `docker compose up --build`); to rebuild this guide as a PDF, `uv run python tools/build_report.py --draft --source docs/PROJECT_GUIDE.md --out docs/PROJECT_GUIDE.pdf --label "Project guide"`.
