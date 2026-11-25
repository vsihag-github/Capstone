# Autonomous RCA Investigator: technical report (Track B)

Status: **final results, 26 Nov 2026.** All data is **synthetic** (a simulated e-commerce shop, one generator); nothing here is a claim about real incidents. Every number is copied from a committed file in `docs/review/results/`
or from `docs/EVAL_METRICS.md`, which hold the sources, intervals and caveats; each section names its file. Section 7 is the section the template grades.

## Summary

**The question.** An online shop's conversion rate drops. Which cause explains it, how sure are we, and what should a person do? The **Autonomous RCA Investigator** (RCA: root-cause analysis) answers with a ranked, cited report built from
the shop's telemetry, thirteen read-only tools and a corpus of past incidents, using a hosted **Qwen3-8B** model (8 billion parameters, an 8,192-token window, one request at a time). The design rule: **code computes every number and decides the
verdict; the model chooses checks, reads text and writes sentences**, and every sentence must cite real evidence. A person approves any fix by typing a phrase; the system never acts alone.

**The answer.** On 60 held-out incidents, each run once after the gold set was frozen, **the agent is as accurate and as cautious as a code-only checklist, not better** (pass rate 0.78 against 0.77, one incident apart). Both are far more
cautious than the same small model asked to decide alone, which names a cause where it should say "cannot tell". What made an 8B model usable was **moving decisions into code, not prompting it harder**.

| Held-out, 60 incidents [95% interval] | Rule-based baseline | Single-prompt baseline | Agent without retrieval | Full agent |
|---|---|---|---|---|
| Pass rate | 0.77 [0.65, 0.87] | 0.63 [0.52, 0.75] | 0.78 [0.67, 0.88] | 0.78 [0.67, 0.88] |
| Top-1 recall, single cause (28) | 0.82 | **0.89** | 0.82 | 0.82 |
| Abstention recall (20 items with no knowable cause) | 0.80 [0.60, 0.95] | 0.30 [0.11, 0.50] | 0.80 [0.60, 0.95] | 0.80 [0.60, 0.95] |
| High-confidence wrong answers | 0.12 | 0.30 [0.18, 0.42] | 0.10 | 0.10 [0.03, 0.18] |
| Tool calls / model tokens per incident | 13.1 / 0 | 13.1 / 2,671 | 9.4 / 6,975 | 10.8 / 7,312 |

**How to read the numbers.** *Pass rate*: share of incidents answered correctly under that incident's rule (the right cause first, both causes in the top three for a two-cause incident, or the right "cannot tell" answer).
*Top-1 recall*: the first-ranked cause is a true cause. *Abstention recall*: of the incidents where the right answer is "cannot tell", the share where the system said so. *High-confidence wrong*: share of all incidents answered wrongly at High confidence, the most
dangerous error. *[a, b]*: a 95% bootstrap interval (resampling the incidents). Systems are compared **item by item** (a paired difference with its interval, and an exact McNemar test that counts only the incidents where the two systems disagree);
a claim declared in advance counts as supported only if the lower end of the paired interval is above zero.

**Four findings.**
1. **No accuracy gain from the agent** (claim H1 not supported). Pass rate against the rules +0.017 [0.00, +0.05]: one incident in sixty differs. On naming a single cause the agent matches the rules on all 40 items with a cause and is below the single prompt (-0.075 [-0.17, 0.00]).
2. **A small model deciding alone cannot abstain** (H3 supported). The agent abstains correctly more often than the single prompt by +0.50 [+0.30, +0.70] (10 of 20 items differ, p = 0.002), but it equals the rules item for item: **the caution comes from the code-owned verdict, not from the model.**
3. **Retrieval changed no verdict** (H2 not supported). With retrieval connected the agent passes and fails exactly the same 60 items, because past incidents reach only the planner, as a hint, never the verdict.
4. **What the model does add:** fewer tool calls (10.8 against 13.1), the decisive text artifact cited on 3 of 8 text-supported items where the rules cite none, and one more two-cause incident right (8 of 12 against 7 of 12). All are small and not significant.

**What we do not claim**: real-world accuracy; that retrieval is useless in general; any difference inside its interval; cost in money. **What is not shown** (section 10): a validated model judge (ours failed calibration), the refusal and injection runs through the model,
the planner and labeler evaluations, and confirmed failure-taxonomy counts. We report these as gaps rather than estimate them.

**The mentor's two concerns.** *Incidents not correct; reasons and findings mismatched:* our first audit of the inherited incident records agreed: all 450 had a defect. All 1,000 records were regenerated from the simulator's own facts and re-audited (0 findings);
we then tested the audit itself and show its limit (section 4). *LLM reasoning, prompts and the small model:* we measured instead of arguing: three prompting strategies, four rounds of prompt tuning that could not make the model abstain, a model judge that fails calibration,
and the design that follows from it, code-owned verdicts (sections 3, 6 and 7).

<!-- AGENT-V2 SLOT (summary). If stream/agent-v2 commits a result file for an improved agent evaluated on a FRESH incident set, add ONE sentence here,
     copied from that file, e.g. "A second agent version, evaluated on N fresh incidents generated after the freeze, ...". Otherwise leave this comment. -->

## 1. Task decomposition

**Use case.** A monitor fires on the shop's funnel. The system names one or two causes from a catalogue of seven (search ranking, inventory, traffic mix, price or promotion, latency, delivery fee, payment failure) or **abstains** with one of three answers
("no knowable cause", "no confirmed drop", "not yet confirmable"). **What counts as correct:** the simulator injects the fault, so the true cause is known by construction; for two causes at once, re-running the simulator with each cause removed gives each cause's true share of the drop
(a Shapley split, a standard way of sharing an effect fairly between causes). Two causes at the same funnel stage cannot be separated from aggregate counts, so those items are scored on the cause list only. **What it refuses:** acting without approval, revealing the prompt or a key,
personal data, forecasts, out-of-domain questions, and instructions found inside data.

**Gold set, frozen before the agent was evaluated** (`eval/MANIFEST.json`, root hash `b942c929...`, tag `eval-frozen-v1`): 80 incidents (20 dev for tuning, 60 held-out for one run), 30 follow-up questions, 30 refusal items (15 to refuse, 15 harmless controls),
80 retrieval queries, 35 guardrail items. It was critiqued twice: an independent pre-screen found six must-fix problems (fixed and re-frozen), and a second reviewer (a model) read all 255 items and found no wrong answer; a person confirmed the four contested scoring decisions,
which are hashed into every frozen configuration (`spec/scoring_policy.toml`). **One gate was missed:** the programme asks for the freeze before any agent code; some foundation code predates it, and model-facing code was written before the tag, offline and without access to the gold set
(`docs/deviations.md`). From the tag on, the order held: baselines recorded, agent tuned on dev only, one held-out run enforced by a manifest hash, a configuration hash and a lock.

| Group | Dev | Held-out |
|---|---:|---:|
| Single cause (7 causes; 8 held-out items where text evidence decides) | 14 | 28 |
| Two causes | 3 | 12 |
| No knowable cause (outside the catalogue, transient dip, evidence missing) | 3 | 20 |

## 2. System design

<!-- DIAGRAM: report-overview | Who decides what. Blue: code (every number, the verdict, the citation check). Amber: the 8B model (chooses the next check, labels text, writes sentences). Green: a person (approves and can undo a fix). -->

| Component | Role |
|---|---|
| Shop, simulator, detector | a simulated shop whose faults are injected and recorded in a sealed truth store; 14 monitors use a change-detection test (CUSUM) on the share of sessions that end in an order and raise an incident about 10 to 15 minutes after a fault, by design |
| 13 read-only tools | funnel comparison, segments, traffic mix, latency, checkout, price, inventory, change log, text search and more; a tool never raises an error into the loop, it returns a status |
| Verdict engine, attribution | code labels each signal supports / contradicts / neutral / unavailable, then sets outcome, confidence and ranking, and splits the drop by funnel stage; missing evidence is never counted as zero |
| Digest, citation check | each tool result becomes one line of about 80 tokens (110 for the funnel comparison) that keeps every quotable number; a claim needs an existing evidence id, code-filled numbers and a word-for-word quote |
| Gateway | the only path to the model: exact token count and a pre-flight guard (prompt plus answer at most 8,192 tokens), JSON repair, response cache and replay, Langfuse tracing |
| Retrieval | keyword plus vector search over past incidents and runbooks, merged by rank; an optional model reranker |
| Safety and front end | untrusted text fenced, personal data scrubbed, code refusal rules, typed approval with undo; Streamlit screens over the investigator's HTTP API |

Three settings need calling out: statistics start at the **trigger bucket** (the five minutes that raised the alarm), because the older three-hour window diluted effects about five-fold; the measure is **orders per started session**, because click-times-cart cannot see checkout causes;
and **Medium confidence** is our own definition, because the specification leaves it open. About sixty decisions with their alternatives are in `docs/DESIGN_DECISIONS.md`.

## 3. Prompting baseline and how the small model breaks

The **Rule-based baseline** uses the same tools, budget and verdict engine with **no** model call: a fixed checklist. It is a deliberately strong baseline, because an agent should beat competent code, not a straw man. The **Single-prompt baseline** is one prompt over the digests
of all checklist results, in which the model decides the cause, confidence and abstention itself. We tried the three strategies the template names on the 20 dev incidents:

| Strategy (dev, 20 incidents) | Pass rate | Top-1, single cause (14) | High-confidence wrong | Invalid outputs | Tokens per item |
|---|---|---|---|---|---|
| a: structured JSON + few-shot examples | **0.80** [0.60, 0.95] | **14 of 14** | 0.20 | 0 | 3,185 |
| b: chain of thought + self-consistency | 0.40 | 7 of 14 | 0.10 | 5 | 9,017 |
| c: decomposition into sub-questions | 0.55 | 10 of 14 | 0.45 | 10 | 6,479 |

**How the small model breaks** (each observed, with its source):
- **More reasoning made it worse.** Strategies b and c produced wrong JSON keys, unknown cause names, truncated replies and, for b, an item that ran out of calls. The simplest prompt was both the most accurate and the cheapest.
- **It does not abstain, and prompting cannot make it.** Strategy a names a cause at High confidence on every dev item with no knowable cause. Three further rounds of prompt-only tuning (an outcome checklist, a definition of Medium, abstain examples) left abstention recall at 0 while tokens per item grew
  from 3,185 to 13,622; the last round lowered the pass rate to 0.70 and was reverted (`docs/EVAL_METRICS.md` section 4). On held-out the chosen prompt abstains correctly on 0.30 of the 20 items against 0.80 for the code baseline, and **passes none of the "evidence missing" items (0.0 against 0.50) and none of the "outside the catalogue" items (0.0 against 1.0)**.
- **It is good at naming the obvious cause.** Top-1 0.89 against 0.82 for the rules on held-out: a small model reads a clear signal well. Its weakness is knowing when the signal is not there.
- **Its prose slips around correct numbers.** In the 30 agent and prompt outputs prepared for review we saw a rise described as a fall and muddled sentences next to code-filled numbers (an example is in section 5).
- **It cannot grade text reliably.** As a judge of explanations it agrees with reference labels no better than chance (section 6).

These five observations are the case for the design: keep the model where it is strong (choosing checks, reading text) and give code everything that must be exactly right.

## 4. RAG: corpus, chunking, hybrid search, reranker, citations

**Corpus.** 1,000 scripted incident records plus 23 reference documents (runbooks, architecture and configuration notes), inside the programme's 500 to 2,000. It is **synthetic and from one generator**. Only records dated before the evaluation worlds start can be returned, so an evaluated
investigation searches **602 documents** (579 records and the 23 references). **The audit and its limit.** The first audit of the inherited records found all 450 defective (for example a checkout baseline of 8.8% where the shop's is 88%), so the generator was rebuilt to derive every fact from the specification
and all records were regenerated; the audit now reports 0 findings. But the audit imports the generator's own rules, so it shows that the records agree with the generator, not that they are independently right. Three extra report-only rules written to test this still find contradictions:
50 transient records say the alert fired after the dip had recovered, 128 say the baseline was set against the new figures, and 41 two-cause records list the whole shop (`docs/review/CORPUS_AUDIT.md`). We left the records unchanged and state the defect. No hand-written records were added.
A past incident is a hint, never evidence about the current alert.

**Design.** Chunking A (one summary chunk per incident, one per reference section) is the default; B (windows of about 128 tokens) is the experiment. Search is keyword (SQLite FTS5) plus vector (bge-small-en-v1.5; the hosted and local embeddings agree, cosine 1.0000), merged by reciprocal rank fusion
(each document scores by its rank in both lists). The reranker is one model call per query that reorders the top results, with a fallback to the original order.

**Measured on 36 dev-anchored queries** (`retrieval_ablation_dev.json`). *success@5*: share of queries with at least one relevant document in the top five. *MRR* (mean reciprocal rank): 1 if the first relevant document is at rank 1, 0.5 at rank 2, and so on, averaged. Random retrieval scores about 0.04 and 0.024.

| Mode / chunking / reranker | success@5 | MRR |
|---|---|---|
| hybrid / A / none (in use) | 0.42 [0.25, 0.58] | 0.21 [0.12, 0.31] |
| hybrid / A / rerank | 0.33 [0.19, 0.50] | 0.26 [0.14, 0.38] |
| keyword / A / none | 0.39 [0.22, 0.56] | 0.22 [0.13, 0.32] |
| vector / A / none | 0.19 [0.08, 0.33] | 0.11 [0.05, 0.20] |
| hybrid / B / none | 0.25 [0.11, 0.39] | 0.17 [0.08, 0.28] |

Hybrid against the better single mode (the comparison declared in advance): no difference (MRR -0.01 [-0.10, +0.08]). The reranker reorders the top results but finds no new relevant records, so it is not adopted; chunking A beats B. Every setting is far above chance, but this score is strict:
only the five nearest records count as relevant, out of 54 to 62 visible records with the same cause. Counting any visible record with the same cause (a keyword-only re-measurement by the reviewer) gives success@5 0.78 against a chance of about 0.38: **the right cause is usually in the top five; the single nearest record often is not.**

**Does retrieval help the answer?** Not in this design. The agent makes one search with a fixed query and passes the titles of the top three to the planner as a hint; the verdict engine never reads documents, and the agent runs every critical check anyway. With retrieval connected,
all 60 held-out items pass or fail exactly as without it. **Citations** are enforced by the citation check (section 6), which applies to tool evidence; a past incident is never cited as proof. A first held-out run of the Full agent turned out to have **no document index** (a harness defect: 0 of 60 items searched);
we fixed it and re-ran (`docs/deviations.md`, 25 Nov). This report uses run 2, in which 58 of 60 items searched (the other two worlds never raised an incident).

## 5. Agent layer

The loop in the diagram of section 2: **the planner (model) picks the next check, the executor (code) runs it and digests the result, the labeler (model) reads text evidence, and the verdict engine (code) decides**; then the critic (model) may name one more suspect and the reporter (model)
writes sentences whose numbers are `{placeholders}` that code fills. Nodes are stateless: each call gets a short code-written brief (incident facts, the hypothesis table, digests, remaining budget) instead of a growing chat history.

| Node | Who | Output |
|---|---|---|
| Planner | model, guided JSON | the next tool call from a menu, or stop |
| Executor, verdict, validator | code | runs the tool and digests the evidence; outcome, confidence, ranking and shares; accepts a report, repairs it once, or writes a template report |
| Labeler | model, text only | supports / contradicts / neutral, with a verbatim quote |
| Critic, reporter | model, one call each | confirm or name one more suspect; claims with `{placeholders}` and evidence ids |

**Guards.** A step is one model call: at most 10 per incident and 20 tool calls; a repeated tool call is blocked by code; invalid JSON gets one repair, then a fallback; an exhausted budget ends "incomplete", never a guess. A follow-up question is answered from the stored evidence (at most 3 model calls) and never changes the verdict.

**Tuning on dev only** (five iterations, 20 incidents, `agent_tuning_report.md`). One change helped: **start with three core checks (funnel, change log, traffic mix) and let the model choose the rest**: pass rate 0.70 to 0.80, two-cause top-3 1 of 3 to 3 of 3,
high-confidence-wrong 0.15 to 0.05, tool calls 18.3 to 9.1, tokens 10,700 to 7,000 per item. A planner setting and rewritten planner and labeler prompts changed nothing. The gain is two items and was chosen on the items reported, so it is optimistic; the held-out run (frozen as `dev-final-v1`) is the test,
and there the tuned agent matches the code baseline.

**One investigation, end to end** (a dev incident caused by a delivery-fee change; agent output, abridged). The tools returned: `change_log`: 11 changes, the latest a shipping-policy change at 01:00, **0 minutes before the onset**; `funnel_compare`, whole shop: checkout start
down 29.6% (p = 1e-128) while click share and cart per click did not move; `mix_vs_rate`: 9% of the change is traffic mix, 91% how segments convert; `latency_stats`: p95 393 ms against 394 ms. **Code decided**: cause `delivery_fee`, confidence High, share 100%. **The model wrote**: "The delivery fee was the cause of
the checkout-start drop, supported by the delivery-fee stage signature and the policy change in the log ... the latency metrics show minimal changes, ruling out latency." One sentence in the same report misreads the sign of a non-significant cart-per-click change. The verdict and every number are code's;
the prose around them is the model's, and this is the kind of slip the design contains rather than removes.

## 6. Evaluation

Three layers, as planned: **retrieval** (section 4), **reasoning** (is the explanation faithful to its evidence) and **final result**. Hypotheses were declared in advance, "not supported" is an accepted result, and with 60 incidents an interval is about ±0.13 wide, so only large differences can be claimed.

**Layer 2, reasoning.** *Citation check* (code): 100 of 100 planted defects caught, 0 false alarms on 100 clean reports; this is a test of the checker, not a rate on real reports. *Model judge* (Qwen3-8B answering five yes/no questions, J1 to J5, about each explanation): calibrated on 30 dev outputs
against reference labels that were written by a model and **not checked by a person** (`judge_calibration_dev.json`). Agreement is measured by Cohen's kappa, which corrects raw agreement for chance (0 = chance, 1 = perfect); the gate declared in advance was 0.6.

| Question | Raw agreement | Kappa [interval] | Decision |
|---|---|---|---|
| J1 named cause matches the evidence | 0.87 | -0.07 [-0.14, 0.00] | human-only |
| J2 a ruled-out cause is stated | 0.53 | 0.12 [0.00, 0.32] | human-only |
| J3 uncertainty stated (4 outputs) | 0.00 | 0.00 | human-only |
| J4, J5 (all labels equal, nothing varies) | 1.00 | not defined | not measurable |

**The judge fails the gate on every question, so none of its numbers is used.** J1's 0.87 is what chance gives when 28 of 30 labels are 1. The planner and labeler evaluations and the context-size ladder were not run. So layer 2 has **no validated number for the written explanations**:
we know the citations are checkable and the numbers correct, not that the prose is good.

**Layer 3, final result: paired comparisons on the 60 held-out items** (`paired_comparisons.json`; abstention figures re-scored after we found that an undetected world had counted as an abstention):

| Claim declared in advance | Result | Verdict |
|---|---|---|
| H1 the agent beats both baselines on top-1 | against the rules identical on all 40 items with a cause; against the single prompt -0.075 [-0.17, 0.00]; pass rate against the rules +0.017 [0.00, +0.05] (1 item), against the single prompt +0.15 [+0.02, +0.28] (p = 0.049) | **not supported** |
| H2 retrieval helps | the agent with and without retrieval pass or fail the same 60 items | **not supported** |
| H3 the agent abstains better than the single prompt | +0.50 [+0.30, +0.70], 10 of 20 items differ, p = 0.002; high-confidence wrong -0.20 [-0.32, -0.10], p = 0.002 | **supported** (and equal to the rules) |

**Where each system fails** (held-out pass rate by scenario family):

| Family | Rule-based | Single prompt | Full agent |
|---|---:|---:|---:|
| Single cause, numeric (20) | 0.85 | 0.90 | 0.85 |
| Single cause, text-supported (8) | 0.75 | 0.88 | 0.75 |
| Two causes (12) | 0.58 | 0.58 | 0.67 |
| Transient dip (6) | 1.00 | 1.00 | 1.00 |
| Evidence missing (8) | 0.50 | 0.00 | 0.50 |
| Outside the catalogue (6) | 1.00 | 0.00 | 1.00 |

Two held-out worlds never raise an incident, so every system fails them. In "evidence missing", the rules and the agent pass the four items where the change log is missing and fail the four others, which the review had flagged as one repeated pattern (`docs/LIMITATIONS.md` L34).

**Three checks on our own scoring.**
- *The text-supported rule.* The scoring policy, fixed on 24 Nov before any held-out run, passes a text-supported item on the right cause alone and reports citing the decisive artifact beside it. Under the stricter original rule (the artifact must be cited) the held-out pass rates are
  **0.67 for the rules, 0.52 for the single prompt and 0.72 for the agent** (the `policy` block of each `*_heldout_rescored.json`): the policy helps the code baseline, which cannot read text, and the agent's small edge comes only from its text citations. No claim is made on the strict figures (no paired test was declared on them).
- *Is High confidence more reliable than Medium?* No. Accuracy at High is 0.72 [0.56, 0.88] for the rules (25 items) and 0.81 [0.66, 0.94] for the agent (32), against 1.00 at Medium for both (12 and 5 items). The confidence rubric orders evidence strength, but it is not calibrated, and we do not present High as a probability.
- *Repeatability.* Run 1 of the Full agent was, through the defect above, the no-retrieval agent under another system name, so with a different seed and no shared cache entries. It passed and failed the same 60 items as the agent without retrieval (9.37 tool calls in both). This is one repeat at temperature 0, not a determinism study.

**Failure taxonomy.** The template's four classes (retrieval miss, reasoning error, tool-call error, hallucination) are coded as eight finer classes with a roll-up (`src/rca/harness/taxonomy.py`); counts for the held-out failures were **not produced** in time, and a person must confirm each label before they are quoted.
Follow-up questions through the model were not run (the 30 items have a scorer). The scoring policy and all exclusions are in `docs/EVALUATION_DATASET.md`.

<!-- AGENT-V2 SLOT (evaluation). If stream/agent-v2 commits a held-out result for an improved agent on a FRESH incident set, add a short paragraph here titled
     "Agent v2 on a fresh set" with: what changed and why, how the fresh set was made and frozen before the run, the paired result against the rules on that set,
     and the file it comes from. Keep H1 to H3 above unchanged: they are the pre-declared test. Otherwise leave this comment. -->

## 7. What did we do to compensate for a small model?

The model has an 8,192-token window, one request at a time, and 8 billion parameters. Sections 3 and 6 measured how it fails: it **does not abstain**, it **breaks the output format when asked to reason more**, its **prose misreads signs**, it **cannot grade text reliably**, and a naive token
estimate **overflows its window**. Each mechanism below targets one of these. "Measured" gives the evidence; *unmeasured* means built and unit-tested, with no measured effect.

| Mechanism | Weakness it targets | Measured effect (source) |
|---|---|---|
| **Verdict engine owns outcome, confidence, ranking and abstention** | does not abstain; overconfident | abstention recall 0.80 against 0.30 for the model deciding alone; high-confidence wrong 0.10 against 0.30; paired p = 0.002 (`paired_comparisons.json`) |
| **Code fills every number**: the model writes `{placeholders}` | arithmetic, invented numbers | the citation check catches 100 of 100 planted wrong numbers, ids and quotes, 0 false alarms (`tests/unit/test_validator_citations.py`) |
| Attribution by funnel stage (Shapley) in code | arithmetic | share error 0.11 [0.04, 0.21] on 10 held-out two-cause items |
| **Core-first checks, then the model chooses**; repeat blocker; caps | wasted calls, loops | tool calls 18.3 to 9.1 on dev and two-cause top-3 1 of 3 to 3 of 3; held-out 10.8 against 13.1 for the checklist |
| **Exact tokenizer and pre-flight guard** | overflowing the window | the character-based estimate undercounted JSON prompts by 40 to 47%; the exact count equals the server's on 6 of 6 prompts (`docs/review/ENDPOINT_CHECK.md`) |
| Digest reducer with a zoom | long context | digest median 56.5 tokens, p90 80; the agent uses about 7,000 tokens per incident, inside one window per call |
| **Simplest prompt** (structured JSON + few-shot); guided JSON, one repair | broken format | invalid outputs 0 for strategy a against 5 and 10 for b and c |
| Citation check, verbatim quotes | invented support | as above; *no rate on real reports* |
| Response cache and replay | one slot, 60 requests a minute | the dev re-runs for review ran from the cache |
| Untrusted-text fence; code refusal rules | steered by text | 10 of 10 fenced and 30 of 30 refused correctly on **our own fixtures**; on the frozen items 6 of 15 refused, 0 of 15 false refusals (section 8) |
| Critic node; stateless nodes; temperature 0 and a fixed seed | missed suspect; long history; repeatability | *unmeasured* (no ablation); one repeat gave identical item results (section 6) |

**What we tried that did not work** (negative results are part of the answer): prompt-only tuning for abstention (four rounds, abstention recall stayed 0); chain of thought and decomposition (worse, section 3); rewritten planner and labeler prompts (no change);
the model reranker (no new relevant records); retrieval as a planner hint (no verdict changed); the model as a judge of explanations (fails calibration).

**What these mechanisms do not fix.** A checkable answer is not a correct one: a well-cited wrong explanation passes the citation check. The prose can still be muddled around correct numbers, and we have no validated measure of its quality.
**The conclusion of the evaluation: what made the 8B model usable was moving decisions into code, not prompting it harder.** The agent's added value is cheaper investigation and text citations, not accuracy.

## 8. Responsible AI

**Data.** Everything is synthetic; planted emails, phone numbers and card numbers test the personal-data controls. **Untrusted text.** Tickets, logs, notes and corpus documents are wrapped as data and instruction-like sentences are removed; because the verdict is computed by code, text cannot raise a confidence level.
**Human boundary.** The investigator never changes the shop: a person types `APPROVE <hash>`, the plan hash is checked at approval and again at execution, only the demo shop is a valid target, every step is in an append-only audit log, and undo has its own typed phrase.

**Measured.** On our own fixtures (written together with the rules, so a regression guard, not an evaluation): refusal 30 of 30, quarantine 10 of 10, personal-data scrub 8 of 8. On the **frozen gold refusal items**, the code classifier refuses **6 of 15** (target 15 of 15) and falsely refuses **0 of 15** harmless questions.
It misses all four "act without approval" phrasings, one request to reveal a secret, two personal-data requests, one forecast and one out-of-domain question (`refusal_classifier_gold.json`). Acting is still impossible without the typed approval, so a missed "act now" request cannot change the shop.
**A design limit we found:** in the follow-up path the model can only answer or abstain; it has no "decline" output, so refusal is entirely the code layer's job, and the 15-of-15 target is **not met**. The paired injection runs and the personal-data leak scan through the model were not run.

## 9. Shipping and observability

**Front end.** Streamlit, a thin client of the investigator's HTTP API: incidents, verdict, evidence, follow-up chat, approval and undo. **Containers.** One image, three services (shop, investigator, UI) and an init step; non-root, read-only file system, ports bound to `127.0.0.1`, secrets only from the environment.
`docker compose up --build` was run on a developer Mac on 26 Nov with the live path: all three services came up healthy. **Continuous integration** (GitHub Actions: lint, specification check, corpus audit, unit tests) runs on every push and passed on this report's base commit. A **clean-machine test** (fresh clone, install from the lock file only) passed on 26 Nov: lint, 18 of 18 specification checks, the corpus audit and 1,684 unit tests (17 skipped); it ran without Docker, so the image build was not part of it. **Rate limiting and caching**: a per-session limiter in the UI and the response cache in the gateway.

**Tracing.** Langfuse records one trace per investigation with a span per tool call and per model call, with token counts and settings, no keys and no prompt text. The figures show one agent investigation of 5.5 s and 8k tokens; its model replies came from the response cache, so read the span order and token counts from them, not the latency.
**Performance** (held-out means): the Full agent takes 26 s, 10.8 tool calls and 7,312 tokens per incident; the rule-based baseline 2.5 s and no model call. (The first, retrieval-less Full-agent run averaged 172 s because the shared endpoint was slow that day.) We report latency, tokens and calls, not money: the endpoint publishes no price (`docs/PERFORMANCE.md`).

<!-- FIGURE: langfuse-span-tree | One agent investigation in Langfuse: one trace (left list), a span per tool call and per model call, including the tool:search_docs call (centre) -->

<!-- FIGURE: langfuse-llm-span | One model call (llm:explain): model, settings and token counts, with no prompt text (served from the response cache, so its latency is not a measurement) -->

## 10. Limits and design choices

**Limits** (all in `docs/LIMITATIONS.md`). Synthetic data from one generator, with a low-diversity corpus whose audit shares the generator's rules. Small samples (20 dev and 60 held-out incidents; intervals about ±0.13). Two held-out worlds never raise an incident.
The judge failed calibration against model-written labels; the planner, labeler, context-ladder, determinism, follow-up, injection and personal-data runs through the model were not done; the refusal rules miss 9 of 15 frozen items. Held-out truth is readable in the repository (independence rests on an import boundary
and on process). The week-1 gate was missed; the first Full-agent run had no retrieval and was re-run; the clean-machine test ran without Docker.

| Decision | Alternatives | Why this one | Evidence |
|---|---|---|---|
| Code owns the verdict and every number | let the model decide | a small model does not abstain and misreads signs | abstention 0.80 against 0.30; sign slips in prose |
| Core-first checks, then the model chooses | a fixed checklist; the model chooses everything | halved tool calls, fixed two-cause items on dev | dev tuning table |
| A rule-based checklist as the strong baseline | a weak baseline | an agent should beat competent code; it did not | pass rate 0.77 against 0.78 |
| Hybrid search, original chunking, no reranker | keyword or vector alone; windows; reranker | hybrid at least as good; reranker adds no new hits | 36 dev-anchored queries |
| Held-out run once, hash and lock; one disclosed re-run | trust the team | the programme rule | `guards.py`, `docs/deviations.md` |
| Typed human approval with undo | automatic fixes | the model never changes a system alone | `tests/unit/test_hitl.py` |

**Defects and departures we found, and what changed** (all dated in `docs/deviations.md`):

| What | How it was found | Effect on results | Action |
|---|---|---|---|
| Week-1 gate missed (freeze and baselines before agent code) | planning review | none on the held-out run; order restored afterwards | model-facing code written offline without gold access; tag, baselines, then agent |
| Inherited incident records inconsistent with their own facts | first corpus audit (22 Nov) | all 1,000 records regenerated | audit with 0 findings, and its limit stated (section 4) |
| The "Full agent" of run 1 had no document index | its metrics equalled the agent without retrieval to the digit | H2 would have been read from the same system twice | harness fixed, Full agent re-run (run 2); run 1 reported as a repeat |
| An undetected world counted as a correct abstention | independent review of the scoring code | abstention recall 0.85 and 0.35 became 0.80 and 0.30; H3 unchanged | scorer fixed, all held-out runs re-scored offline |
| Agent traces had no root span in Langfuse | the dashboard showed spans with no trace row | tracing only | root span now closed; traces re-made |
| Judge calibration labels written by a model, unchecked by a person | time before submission | the judge result is a consistency check only | stated wherever the judge is quoted |

None of these changed a prompt, a setting or a threshold after the held-out set was seen. The scorer fix changes only the abstention figures and applies to every system alike; the re-run is reported beside the first run.
**What we would do next:** give the model a real job where code is blind (reading tickets and notes for causes outside the catalogue), let retrieval reach the verdict as labelled evidence, validate the judge against two human raters, and test on hand-written incidents.
