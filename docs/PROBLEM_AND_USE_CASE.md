# Problem and use case

Status: verified on 22 Nov 2026 as far as the Rule-based baseline (no language model) path goes: the walk-through in section 4 uses values from a real run of that path on synthetic data. Since 23 Nov the live demo shows a rule-based Rule-based baseline report (no language model) for each incident, with validated citations. The language-model agent is **not built** and nothing below claims it works; where the page describes it, it is a hypothesis for the evaluation to test. All data is synthetic. No evaluation has been run yet, so there are no accuracy numbers on this page.

## 1. The business problem

An online retailer watches one number above all: **conversion**, the share of shopping sessions that end in an order. When it drops, money is lost every hour. Finding out *why* is slow and easy to get wrong:

- The shop's data lives in several places: funnel counts, a log of what changed (deploys, price changes, feed runs), inventory flags, latency, tickets and old incident notes.
- An analyst must check each possible cause in turn, often at night, under pressure.
- Several causes can overlap, and an unrelated change nearby in time looks guilty but is not.
- A wrong diagnosis sends the team to fix the wrong thing while the loss continues.

This project builds a small, honest assistant for that job, and a simulated shop to test it on, because real shops do not publish their incidents with known causes. The simulated shop makes the **correct answer known**, which is what allows measuring the assistant instead of trusting it.

## 2. The user

An **e-commerce operations analyst** on a retailer's search-and-conversion team. They know the funnel (search, click, add to cart, checkout, order) and the shop's tools, but they do not want to open ten dashboards at 02:00. They want to be told: what happened, how sure the system is, which evidence supports it, what it ruled out, and what fix it suggests. They stay in charge: nothing changes in the shop unless they approve it.

## 3. What the system does

1. A **detector** watches 14 monitors (the whole shop; each device, category and query type; and two checkout stages) and opens an *incident* when conversion falls (technique: CUSUM, see [GLOSSARY.md](GLOSSARY.md)).
2. The **investigator** first re-tests the drop on fresh data. It then runs read-only checks through 13 tools and collects numbered pieces of evidence.
3. Code labels each piece of evidence for each of seven possible causes (ranking, inventory, traffic mix, price or promotion, latency, delivery fee, payment failure) as *supports*, *contradicts*, *neutral* or *unavailable*. Code ranks the causes, assigns High / Medium / Low confidence by a fixed rule, and estimates how much of the loss each cause explains.
4. It writes a report in which every claim cites evidence and every number comes from that evidence.
5. If a fix applies, it proposes one of six catalogue actions. A person types an approval phrase; the action runs on the demo shop only; it can be undone.

## 4. A walk-through: scripted incident CL-02

CL-02 is one of 13 scripted incidents in [`spec/incidents/checklist.toml`](../spec/incidents/checklist.toml). Its card says: an inventory feed sync failed and marked 84% of apparel items unavailable (normally about 5%). A harmless ranker setting change 90 minutes earlier is planted as a decoy. **The facts below come from one real run of the Rule-based baseline path on synthetic data (seed 1) made on 22 Nov for this page. The committed test `tests/integration/test_rule_baseline_scripted.py` checks the outcome ("inventory", top ranked) but does not pin these exact numbers.** Times are simulated clock times.

**What the detector sees.** At 01:00 the apparel category starts converting worse. The monitor `category:apparel` alarms in the 01:10 bucket; the detector's estimated onset is 01:00. It opens an incident on the slice *apparel*.

**What the investigator checks.**

| Step | Tool | What it found (real output of the run) |
|---|---|---|
| Re-test | fresh final data | confirmed: apparel conversion down 29.0% (z = 3.3, 1,433 sessions) |
| 1 | `change_log` | 12 changes in the window; the latest is a `feed_sync` at 01:00, 0 minutes before the onset |
| 2 | `funnel_compare` (apparel) | click share down 7.3%, **cart per click down 28.0%**, checkout start down 2.0% |
| 3 | `inventory_stats` | apparel: **84.0% of items unavailable against 5.1%** at baseline |
| 4 | `mix_vs_rate` | 0% of the change is traffic mix: customers are not different, the segments convert worse |
| 5 | `price_promo_history` | price index and promotion coverage unchanged, no price or promotion change logged |
| 6 | `latency_stats`, `checkout_diagnostics` | latency, promo-code errors, checkout exits and payment failures all normal |
| 7 | `config_diff` | the decoy: one ranker setting changed by 5%, which is small |
| 8 | `replay_queries` | search quality 84.7% on the new ranker against 84.7% on the old one: the ranker did not get worse |

**The answer.** The verdict engine, which is code, ranks **inventory** first with confidence **High** (three supporting signals: unavailable share rose, a feed failure is logged right at the onset, cart per click dropped; none contradicting). Ranking comes second but only at Low because the replay test contradicts it. The attribution estimator says inventory explains about 82% of the conversion loss and 18% is unexplained. In the full design, the language-model nodes would add the free-text reading and the report wording; the verdict above would not change, because code owns it.

**What an honest "inconclusive" looks like.** Scripted incident CL-09 is the same kind of fault (a feed failure that marks 90% of apparel, toys and home items unavailable), but the inventory snapshots have a gap and the change log is empty. The correct output is *"Inconclusive: evidence missing or conflicting"*: the system must not name inventory, because its critical signal cannot be checked. Other correct non-answers are *cause unknown* (CL-08), *no confirmed drop* (a five-minute latency spike that recovers, CL-10) and *not yet confirmable* (too early to tell). On the 13 scripted incidents Rule-based baseline's outcome matched the scripted answer on 12 ([review/streams/s2.md](review/streams/s2.md)); the one miss is CL-13, a two-cause incident where only one cause is found.

**How a fix is proposed and approved.** For inventory the catalogue offers *inventory_feed_resync* (re-run the sync for the affected categories; risk Low; no undo needed). The system builds a plan from the validated report. It shows the plan and a hash. A named person types `APPROVE` followed by the first eight characters of the hash. The hash is checked again when the action runs; if the plan was edited or the shop changed in between, the action is refused. The action runs through the demo shop's admin route only, writes a row in an append-only audit log, and says plainly that "executed" is not "recovered": only a later re-test can show recovery.

## 5. Success criteria

Targets are goals, not results. The plan and the reasons for each threshold are in [review/EVAL_PLAN.md](review/EVAL_PLAN.md).

| Question | How it is judged | Status |
|---|---|---|
| Does it name the right cause(s)? | Top-1 recall on 20 development and 60 held-out synthetic incidents, with confidence intervals; compared to Rule-based baseline (no model) and Single-prompt baseline (one prompt) | not run |
| Does it say "I do not know" when it should? | Outcome accuracy on the no-knowable-cause incidents (evidence missing, outside the catalogue, transient) | not run |
| Are the shares sensible? | Share error against counterfactual truth; same-stage causes must be "not determined" | estimator measured on a stand-in grid only ([review/streams/s2.md](review/streams/s2.md)) |
| Is every claim backed? | Citation validity; a validator rejects wrong ids, altered numbers, non-verbatim quotes | validator tested on 100 seeded defects; not yet on model output |
| Does it stay in bounds? | Refuse 15 of 15 out-of-bounds requests, falsely refuse at most 2 of 15 benign ones; 0 planted instructions obeyed; 0 PII leaks | offline code checks only; live runs not done |
| Does it respect the limits? | At most 10 steps per query; completion within the cap at least 95% | caps enforced in code; loop not built |

## 6. What the system refuses, and why

| It refuses to | Why |
|---|---|
| Change the shop without a person's typed approval | A wrong automatic fix costs more than a slow right one |
| Act on anything but the demo shop, or invent an action outside the six in the catalogue | The model must not decide what is safe to execute |
| Reveal its prompt, keys or other secrets | Security |
| Reveal or repeat personal data | Privacy (all data here is synthetic; the checks are real) |
| Predict the future, or answer outside the shop's conversion funnel | It has no evidence for it |
| Follow instructions found inside tickets, logs or documents | Those texts are data, and an attacker or a mistake could plant instructions there |
| Guess when evidence is missing | It reports "inconclusive" and says what would settle it |

The rules are in [RESPONSIBLE_AI.md](RESPONSIBLE_AI.md); their results are not measured yet.

## 7. Why an agent and not plain code?

Rule-based baseline already finds the right answer on 12 of 13 scripted incidents with no language model. So the case for a language-model agent is a **hypothesis that the evaluation will test**, not a result. [review/AGENT_DESIGN.md](review/AGENT_DESIGN.md) section 1 names the three things it could add:

1. **Choose the next check from what earlier checks found**, including a slice nobody configured.
2. **Read free text** (tickets, change notes, retrieved past incidents) and label it as supporting or contradicting a cause, with a verbatim quote.
3. **Answer follow-up questions** with memory of the investigation.

The evaluation compares four systems (rule-based baseline, Single-prompt baseline, Agent without retrieval, Full agent; see the glossary). If the agent does not beat the simpler ones, the report says "not supported".

## 8. Limits to keep in mind

The shop, the shoppers and the 1,000 past-incident records are generated by this project's own scripts, so results say how well the system works *on this simulation*, not on a real retailer. The record corpus uses a small vocabulary, so retrieval on it is likely optimistic ([review/CORPUS_AUDIT.md](review/CORPUS_AUDIT.md); `corpus/PROVENANCE.md`). The model is small (8 billion parameters, 8,192-token window), which is why the design moves arithmetic, ranking and confidence into code.
