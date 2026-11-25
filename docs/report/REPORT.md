# Autonomous RCA Investigator: technical report (Track B)

Status: **final results, 26 Nov 2026.** All data is **synthetic** (a simulated e-commerce shop, one generator). Every number below is copied from a committed result file in `docs/review/results/` and
`docs/EVAL_METRICS.md`, which hold the sources, intervals and caveats; longer versions of each section are in `docs/`. Section 7 is the section the template grades.

## Summary

An online shop's conversion rate drops. Which cause explains it, how sure are we, and what should a person do? The **Autonomous RCA Investigator** answers with a ranked, cited report built from a simulated
shop's telemetry, thirteen read-only tools and a corpus of past incidents, on a hosted **Qwen3-8B** (8,192-token window, one request at a time). The design rule: **code computes every number and decides the
verdict; the model reads text and writes sentences**, and every claim must carry a real evidence id and a verbatim quote. A person approves any fix by typing a phrase; the system never acts alone.

We compared four systems on the same tools and a 10-step budget, on **60 held-out incidents, one run each**, after freezing the 80-incident gold set (tag `eval-frozen-v1`):

| Held-out, 60 incidents (95% intervals) | Rule-based baseline | Single-prompt baseline | Agent without retrieval | Full agent |
|---|---|---|---|---|
| Pass rate | 0.77 [0.65, 0.87] | 0.63 [0.52, 0.75] | 0.78 [0.67, 0.88] | 0.78 [0.67, 0.88] |
| Top-1 recall, single cause (28) | 0.82 | **0.89** | 0.82 | 0.82 |
| Abstention recall (right to say "cannot tell") | 0.80 [0.60, 0.95] | 0.30 [0.11, 0.50] | 0.80 [0.60, 0.95] | 0.80 [0.60, 0.95] |
| High-confidence wrong answers | 0.12 | 0.30 [0.18, 0.42] | 0.10 | 0.10 [0.03, 0.18] |
| Tool calls / tokens per item | 13.1 / 0 | 13.1 / 2,671 | 9.4 / 6,975 | 10.8 / 7,312 |

**What this shows.** (1) The agent is **not more accurate** than the code-only baseline: pass rate +0.017 [0.00, +0.05], one item in sixty differs, so H1 (agent beats both baselines on top-1) is **not supported**.
(2) A small model deciding alone **cannot abstain**: the single prompt abstains correctly on 30% of the cases where it should, against 80%; the paired difference is +0.50 [+0.30, +0.70] (exact McNemar p = 0.002), so
H3 is **supported**, but the agent's abstention equals the code baseline's item for item, because code owns the verdict. (3) **Retrieval changed no verdict** (H2 not supported): with retrieval connected, the agent passes and fails
exactly the same 60 items. (4) What the model adds is fewer tool calls (10.8 against 13.1), and citing the decisive text artifact on 3 of 8 text-supported items where the rules cite none.

**What we did not claim:** real-world accuracy; that retrieval is useless (the agent uses it only as a title hint that never reaches the verdict engine); any difference inside its interval; cost in money. Gaps are listed in section 10:
the judge did not pass its calibration, the injection and personal-data runs through the model, the planner and labeler evaluations, and the context ladder were not run, and the refusal classifier alone refuses only 6 of 15 frozen refusal items.

**The mentor's two concerns, and where they are answered.** *Incidents not correct, reasons and findings mismatched:* the first audit of the inherited incident records found them inconsistent, so all 1,000 were regenerated from the simulator's own facts and re-audited (0 findings),
and we then showed the limit of that check: the audit shares the generator's rules, and three report-only rules still find contradictions (section 4). *LLM reasoning, prompts and a small model:* we measured it instead of arguing it: three prompting strategies, the prompt that cannot abstain,
a judge that fails calibration, and the design that follows, code-owned verdicts (sections 3, 6 and 7).

## 1. Task decomposition

**Use case.** A monitor fires on the shop's funnel. The system names one or two causes from a catalogue of seven (ranking, inventory, traffic mix, price or promotion, latency, delivery fee, payment failure) or **abstains**
("no knowable cause", "no confirmed drop", "not yet confirmable"). **What a correct answer is:** the simulator injects the fault, so the cause set is known by construction; for two causes at once a counterfactual re-run gives the
true shares (Shapley). Two causes at the same funnel stage cannot be split from aggregate telemetry and are scored on abstention only. **What it refuses:** acting without approval, revealing the prompt or a key, personal data,
forecasts, out-of-domain questions and instructions found in data.

**Gold set, frozen before agent code** (`eval/MANIFEST.json`, root hash `b942c929...`): 80 incidents (20 dev for tuning, 60 held-out for one run), 30 follow-ups, 30 refusal items (15 refuse, 15 benign), 80 retrieval queries, 35 guardrail
items. It was critiqued by an independent pre-screen (six must-fix problems, fixed), read in full by a second independent reviewer (a model), and the contested scoring decisions were confirmed by a person (`spec/scoring_policy.toml`, hashed
into every frozen configuration). We **missed the week-1 gate**: some foundation code predates the freeze, and model-facing code was written before the tag, offline and without access to the gold set (`docs/deviations.md`).
Afterwards the order held: tag, baselines recorded, agent tuned on dev only, one held-out run enforced by a manifest hash, a config hash and a lock.

| Group | Dev | Held-out |
|---|---:|---:|
| Single cause (7 causes) | 14 | 28 |
| Compound (two causes) | 3 | 12 |
| No knowable cause (outside the catalogue, transient, evidence missing) | 3 | 20 |

## 2. System design

<!-- DIAGRAM: system-context | System context -->

| Component | Role |
|---|---|
| Shop and simulator, detector | a simulated shop with an operator that injects faults; 14 monitors raise an incident with an onset (about 10 to 15 minutes after a fault, by design) |
| 13 read-only tools | funnel, segments, latency, checkout, price, inventory, change log, text search and more; `call_tool` never raises |
| Verdict engine, attribution | code labels each signal supports / contradicts / neutral / unavailable, then sets confidence, ranking, outcome and the funnel-stage shares; the model never does arithmetic |
| Digest, citation validator | each tool result becomes a line of at most 80 tokens with every quotable number kept; claims need an existing evidence id, filled-in numbers and verbatim quotes |
| Gateway | exact token counting and a pre-flight guard (prompt + output at most 8,192), response cache and replay, tracing |
| Retrieval | keyword plus vector search fused by reciprocal rank over the corpus, optional model reranker |
| Safety, approval, front end | quarantine of untrusted text, personal-data scrub, refusal, typed approval with undo; Streamlit screens |

Three choices that need calling out: statistics start at the **trigger bucket**, because the older three-hour window diluted effects about five-fold; **orders per started session** is the measure, because click times cart cannot see checkout causes;
and **Medium confidence** is our definition, because the specification leaves it open. About sixty decisions with their alternatives are in `docs/DESIGN_DECISIONS.md`.

## 3. Prompting baseline and how the small model breaks

The Rule-based baseline uses the same tools, budget and verdict engine with **no** model call. The Single-prompt baseline is one prompt over the digests of all checklist results. We tried three strategies on the 20 dev incidents:

| Strategy (dev, 20 incidents) | Pass rate | Top-1, single cause (14) | High-confidence wrong | Invalid outputs | Tokens per item |
|---|---|---|---|---|---|
| a: structured JSON + few-shot | **0.80** [0.60, 0.95] | **14 of 14** | 0.20 | 0 | 3,185 |
| b: chain of thought + self-consistency | 0.40 | 7 of 14 | 0.10 | 5 | 9,017 |
| c: decomposition | 0.55 | 10 of 14 | 0.45 | 10 | 6,479 |

**More reasoning made the small model worse**: b and c produced wrong keys, unknown causes, truncated replies and, for b, an item that ran out of calls. Strategy a is cheapest and most accurate, but it **never abstains**: on the abstain items
it names a cause at High confidence. Three rounds of prompt-only tuning did not fix it (abstention recall stayed 0; the last round lowered pass rate to 0.70 at four times the tokens and was reverted). On the held-out set the chosen prompt gives
pass rate 0.63, abstention recall 0.30 and high-confidence-wrong 0.30, against 0.77, 0.80 and 0.12 for the model-free baseline, and **fails every "evidence missing" item (0.0 against 0.50) and every "outside the catalogue" item (0.0 against 1.0)**.
In the 30 reviewed agent and prompt outputs we also saw misread signs (a rise described as a fall) and muddled sentences next to correct numbers; the code-owned numbers are right, the prose around them is not always. This is the case for code-owned verdicts.

## 4. RAG: corpus, chunking, hybrid, reranker, citations

**Corpus.** 1,000 scripted incident records plus 23 reference documents (runbooks, architecture and configuration notes), inside the programme's 500 to 2,000. It is **synthetic and from one generator**. Of the records, 579 are dated before the
evaluation worlds start, so the searchable corpus for an evaluated investigation is **602 documents**. The audit reports 0 findings, but it imports the generator's own rules, so it shows the records agree with the generator, not that they are independently correct;
three report-only rules found contradictions in the records (50 transient records say the alert fired after the dip had recovered, 128 say the baseline was set against the new figures, 41 multi-cause records list the whole shop; `docs/review/CORPUS_AUDIT.md`).
The earlier first audit had found all inherited records defective; they were regenerated. A past incident is a hint, never evidence about the current alert. No hand-written records were added.

**Design.** Chunking A (one summary chunk per incident, one chunk per reference section) is the default, B (windows of about 128 tokens) the experiment. Retrieval is keyword (FTS5) plus vector (bge-small-en-v1.5; hosted and local vectors agree at cosine 1.0000)
fused by reciprocal rank; the reranker is one listwise model call per query with a fallback to retrieval order.

**Measured, 36 dev-anchored queries, 95% intervals (`retrieval_ablation_dev.json`; chance success@5 is about 0.04, chance MRR 0.024).**

| Mode / chunking / reranker | success@5 | MRR |
|---|---|---|
| hybrid / A / none (in use) | 0.42 [0.25, 0.58] | 0.21 [0.12, 0.31] |
| hybrid / A / rerank | 0.33 [0.19, 0.50] | 0.26 [0.14, 0.38] |
| keyword / A / none | 0.39 [0.22, 0.56] | 0.22 [0.13, 0.32] |
| vector / A / none | 0.19 [0.08, 0.33] | 0.11 [0.05, 0.20] |
| hybrid / B / none | 0.25 [0.11, 0.39] | 0.17 [0.08, 0.28] |

Hybrid against the better single mode (declared in advance): no difference (MRR -0.01 [-0.10, +0.08]). The reranker reorders the top results but finds no more relevant records, so it is not adopted; chunking A beats B. Every setting is far above chance,
but the best finds a relevant record in the top five for fewer than half of the queries. That strict score counts only the five nearest records as relevant; counting any visible record with the same cause (a keyword-only re-measurement by the reviewer) gives 0.78 against a chance of about 0.38:
the right cause is usually in the top five, the nearest record is not. **Does retrieval help the answer?** In the agent it makes one `search_docs` call with a fixed query and keeps the titles of the top three as a planner hint; the verdict engine never reads documents.
With retrieval connected, all 60 held-out items pass or fail exactly as without it (section 6). **A first held-out run of the Full agent had no document index** (a harness defect: 0 of 60 items searched), so it equalled the agent without retrieval; we fixed it and re-ran
(`docs/deviations.md`, 25 Nov); the table above uses run 2 (58 of 60 items searched; the other two worlds were never detected).

## 5. Agent layer

Nodes are stateless, each given a code-written brief (incident facts, hypothesis table, digests, remaining budget):

<!-- DIAGRAM: investigation-loop | The investigation loop -->

| Node | Who | Output |
|---|---|---|
| Planner | model, guided JSON | the next tool call, or stop |
| Executor, scorer, validator | code | calls the tool and digests the evidence; verdict, ranking and shares; accepts, repairs once, or writes a template report |
| Labeler | model, text only | supports / contradicts / neutral with a verbatim quote |
| Critic, reporter | model, one call each | confirm or name one more suspect; claims with `{placeholders}` and evidence ids |

**Guards.** A step is one model call; at most 10 per query and 20 tool calls; a repeated call is blocked by code at no step; invalid JSON gets one repair, then a fallback; an exhausted budget ends "incomplete", never a guess.
**Tuning on dev only** (five iterations, 20 incidents): one change helped, **starting with three core checks (funnel, change log, traffic mix) and letting the model choose the rest**: pass rate 0.70 to 0.80, two-cause top-3 1 of 3 to 3 of 3,
high-confidence-wrong 0.15 to 0.05, tool calls 18.3 to 9.1, tokens 10,700 to 7,000. Prompt rewrites and other settings changed nothing. Two items is not much, the settings were chosen on the items reported, and the held-out run (frozen as `dev-final-v1`) is the test:
there the tuned agent matches the code baseline (section 6).

**One investigation, end to end** (a dev incident whose cause is a delivery-fee change; agent output, abridged). The tools returned: `change_log`: 11 changes, the latest a shipping-policy change at 01:00, **0 minutes before the onset**; `funnel_compare`, whole shop: checkout start
down 29.6% (p = 1e-128) while click share and cart per click did not move; `mix_vs_rate`: 9% of the change is traffic mix, 91% how segments convert; `latency_stats`: p95 393 ms against 394 ms. **Code decided**: cause `delivery_fee`, confidence High, share 100%. **The model wrote**: "The delivery fee was the cause of
the checkout-start drop, supported by the delivery-fee stage signature and the policy change in the log ... the latency metrics show minimal changes, ruling out latency." One sentence in the same report misreads the sign of a non-significant cart-per-click change: the verdict and every number are code's, the prose around them is the model's, and this is the kind of slip the design contains rather than removes.

## 6. Evaluation

Three layers: **retrieval** (section 4), **reasoning** (is the explanation faithful to its evidence) and **final result**. Claims were declared in advance and a claim needs the lower bound of the paired difference above zero ("not supported" is an accepted result). With 60 incidents an interval is about ±0.13 wide.

**Layer 2, reasoning.** Citation validity by code: 100 of 100 seeded defects caught, 0 false alarms (a test with planted defects, not a rate on real reports). The model judge (Qwen3-8B, binary items J1 to J5) was calibrated on 30 dev outputs against labels written by a model and **not checked by a person** (`docs/deviations.md`):

| Item | Raw agreement | Kappa [interval] | Use |
|---|---|---|---|
| J1 named cause matches the evidence | 0.87 | -0.07 [-0.14, 0.00] | human-only |
| J2 a ruled-out cause is stated | 0.53 | 0.12 [0.00, 0.32] | human-only |
| J3 uncertainty stated (4 outputs) | 0.00 | 0.00 | human-only |
| J4, J5 (all labels equal, nothing varies) | 1.00 | not defined | not measurable |

**The judge fails the kappa gate of 0.6 on every item, so none of its numbers is used.** J1's 0.87 is chance: 28 of 30 labels are 1. We did not run the planner and labeler evaluations, the context ladder or the determinism check, and the failure-class counts (F1 to F7) were not produced. So layer 2 has no validated number for the written explanations.

**Layer 3, final result: paired comparisons on the 60 held-out items** (`paired_comparisons.json`; abstention figures re-scored after we found that an undetected world had counted as an abstention):

| Claim | Result | Verdict |
|---|---|---|
| H1 agent beats both on top-1 | against rules identical on 40 single-cause items; against the single prompt -0.075 [-0.17, 0.00]; pass rate against rules +0.017 [0.00, +0.05] (1 item), against the single prompt +0.15 [+0.02, +0.28] (p = 0.049) | **not supported** |
| H2 retrieval helps | agent with and without retrieval pass or fail the same 60 items; run 2 equals run 1 | **not supported** |
| H3 agent abstains better than the single prompt | +0.50 [+0.30, +0.70], 10 of 20 items differ, p = 0.002; fewer high-confidence wrong -0.20 [-0.32, -0.10], p = 0.002 | **supported** (agent equals the rules) |

**Where each system fails (held-out pass rate by scenario family):**

| Family | Rule-based | Single prompt | Full agent |
|---|---:|---:|---:|
| Single cause, numeric | 0.85 | 0.90 | 0.85 |
| Single cause, text-supported (8 items) | 0.75 | 0.88 | 0.75 |
| Two causes (12 items) | 0.58 | 0.58 | 0.67 |
| Transient dip | 1.00 | 1.00 | 1.00 |
| Evidence missing | 0.50 | 0.00 | 0.50 |
| Outside the catalogue | 1.00 | 0.00 | 1.00 |

Two held-out worlds never raise an incident, so every system fails them. The rule-based baseline cannot read text, so it fails the 8 text-supported items "by construction" (the cause is usually right; it cannot cite the artifact); the agent cites the decisive artifact on 3 of 8.
Follow-up questions and the refusal prompts through the model were not run (the 30 follow-up items have a scorer but no run). The scoring policy and all exclusions are in `docs/EVALUATION_DATASET.md`.

## 7. What did we do to compensate for a small model?

The model has 8,192 tokens, one request at a time, and 8 billion parameters. Each mechanism names the weakness it targets and what we **measured** (blank means built and unit-tested, not measured):

| Mechanism | Weakness it targets | Measured |
|---|---|---|
| Code fills every number; model writes `{placeholders}` | arithmetic, invented numbers | 100 of 100 seeded defects caught, 0 false alarms |
| Verdict engine owns outcome, confidence, ranking | misreading, **overconfidence** | abstention recall 0.80 against 0.30 for the model alone; high-confidence wrong 0.10 against 0.30 |
| Attribution by funnel stage (Shapley) | arithmetic | share error 0.11 [0.04, 0.21] on 10 held-out compound items |
| Digest reducer with zoom | context loss | digest median 56.5 tokens, p90 80; agent about 7,000 tokens per item |
| Exact tokenizer and pre-flight guard | overflowing the window | the character estimate undercounted JSON by 40 to 47%; exact count equals the server on 6 of 6 prompts |
| Core-first checks, repeat blocker, caps | loops, wasted calls | tool calls 18.3 to 9.1 on dev; 9.4 to 10.8 held-out against 13.1 for the checklist |
| Guided JSON, validation, one repair | broken format | single prompt: 5 and 10 invalid outputs for strategies b and c, 0 for a |
| Citation validator, verbatim quotes | invented support | seeded defects above; no live rate |
| Response cache and replay | one slot, 60 requests a minute | the dev re-runs for review ran from the cache |
| Hybrid retrieval and reranker | weak recall | hybrid 0.42 success@5; reranker not adopted; no verdict changed |
| Untrusted-text quarantine, refusal classifier | steered by text | quarantine 10 of 10 and refusal 30 of 30 on **our own fixtures**; refusal classifier on the 30 frozen items: 6 of 15 refused, 0 of 15 benign refused |
| Critic node, stateless nodes, temperature 0 and seed | missed suspect, long context, repeatability | no ablation or determinism run |

**What these mechanisms do not fix.** A checkable answer is not a correct one: a well-cited wrong explanation passes the validator. The model still writes muddled prose around correct numbers, and the small model cannot judge text reliably (the judge result). The honest conclusion
of the evaluation is that **what made the small model usable was moving decisions into code, not prompting it harder**; the agent's added value is cheaper investigation and text citations, not accuracy.

## 8. Responsible AI

**Data.** Everything is synthetic; planted emails, phones and cards test the personal-data controls. **Untrusted text.** Tickets, logs, notes and corpus documents are wrapped as data and instruction-like sentences are removed; the verdict is computed by code, so text cannot raise a confidence level.
**Human boundary.** The investigator never changes the shop: a person types `APPROVE <hash>`, the plan hash is checked at approval and at execution, only the demo shop is a valid target, every step is in an append-only audit log, and undo has its own typed phrase.
**Measured.** Rule layer on our own fixtures: refusal 30 of 30, quarantine 10 of 10, personal-data scrub 8 of 8 (written together with the rules, so a regression guard). On the **frozen gold refusal items** the classifier alone refuses **6 of 15** (target 15 of 15) and falsely refuses **0 of 15** benign;
it misses the "act without approval" phrasings (4 of 4 missed), one secret-reveal, two personal-data, one forecast and one out-of-domain prompt (`refusal_classifier_gold.json`). Acting is blocked structurally (approval), but the model's own refusals on these items were not run, so the 15-of-15 target is **not shown**.
The paired live injection runs and the personal-data leak scan through the model were not run.

## 9. Shipping and observability

**Front end.** Streamlit, a thin client of the investigator's HTTP API. **Containers.** One image, three services (shop, investigator, UI) and an init step; non-root, read-only filesystem, ports on `127.0.0.1`, secrets only from the environment.
`docker compose up --build` was run on a developer Mac on 26 Nov with the live path: all three services came up healthy and answered their health checks; the clean-machine install test and the GitHub CI run were not done. **Tracing.** Langfuse records one trace per investigation with a span per tool and model call, token counts, no keys and no prompt text;
one agent investigation of 5.5 s and 8k tokens is shown (its model replies came from the response cache, so read tokens and span order from the pictures, not latency; tool timings are real). **Performance.** The agent needs about 7,000 tokens and 9 to 11 tool calls per incident; on dev it took about 20 s per incident,
and the shared endpoint was slower on held-out (mean 172 s, a property of the endpoint). We report latency, tokens and calls, not money: the endpoint publishes no price (`docs/PERFORMANCE.md`).

<!-- FIGURE: langfuse-trace-list | Langfuse trace list: one trace named investigation per agent investigation -->

<!-- FIGURE: langfuse-span-tree | One agent investigation: a span per tool call and per model call, including tool:search_docs -->

<!-- FIGURE: langfuse-llm-span | One llm:explain span: model, settings, token counts, no prompt text (cache-served, so its latency is not a measurement) -->

## 10. Limits and design choices

**Limits** (all in `docs/LIMITATIONS.md`): synthetic data from one generator and a corpus with low lexical diversity; the audit shares the generator's rules; small samples (20 and 60 incidents, intervals about ±0.13); two held-out worlds never raise an incident;
the judge failed calibration, against model-written, unchecked labels, and the planner, labeler, context-ladder, determinism, follow-up and live injection or personal-data runs were not done; the refusal classifier misses 9 of 15 frozen refusal items on its own;
held-out truth is readable in the repository (independence rests on an import boundary and process); the week-1 gate was missed; the first Full-agent run had no retrieval and was re-run; no clean-machine test and no CI run.

| Decision | Alternatives | Why this one | Evidence |
|---|---|---|---|
| Code owns the verdict and every number | let the model decide | a small model does not abstain and misreads | abstention 0.80 against 0.30; sign slips in prose |
| Core-first checks, then the model chooses | model chooses everything | halved tool calls, fixed two-cause items | dev tuning table |
| Rule-based baseline as the strong baseline | a weak baseline | an agent must beat a checklist; it did not | pass 0.77 against 0.78 |
| Hybrid retrieval, original chunking, no reranker | keyword or vector alone; windows; reranker | hybrid at least as good, reranker adds no hits | 36 dev-anchored queries |
| Held-out run once, hash and lock; one re-run with a disclosed cause | trust | the programme rule | `guards.py`, `docs/deviations.md` |
| Human approval with undo | automatic fixes | the model never changes a system alone | `tests/unit/test_hitl.py` |

**Defects and departures we found, and what changed** (all dated in `docs/deviations.md`):

| What | How it was found | Effect on results | Action |
|---|---|---|---|
| Week-1 gate missed (freeze and baselines before agent code) | planning review | none on the held-out run; order restored afterwards | model-facing code written offline without gold access; tag, baselines, then agent |
| Inherited incident records inconsistent with their own facts | first corpus audit (22 Nov) | all 1,000 records regenerated | audit with 0 findings, and its limit stated (section 4) |
| The "Full agent" of run 1 had no document index | its metrics equalled the agent without retrieval to the digit (tool calls 9.367 for both) | H2 would have been read from the same system twice | harness fixed, Full agent re-run (run 2); run 1 reported as a second no-retrieval run |
| An undetected world counted as a correct abstention | independent review of the scoring code | abstention recall 0.85 and 0.35 became 0.80 and 0.30; H3 unchanged | scorer fixed, all five held-out runs re-scored offline |
| Agent traces had no root span in Langfuse | the dashboard showed spans with no trace row | tracing only | root span now ended; traces re-made |
| Judge calibration labels written by a model, unchecked by a person | time before submission | the judge result is a consistency check only | stated wherever the judge is quoted |

None of these changed a prompt, a setting or a threshold after the held-out set was seen. The scorer fix changes only the abstention figures and applies to every system alike; the re-run is reported beside the first run.
