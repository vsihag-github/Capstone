# Why the agent does not beat the rules, and what v2 changes (25 Nov 2026, night)

Synthetic data. Held-out numbers below are the committed aggregates (`docs/EVAL_METRICS.md`, `docs/review/results/*.json`); no
per-item held-out row and nothing under `eval/truth/` was read. Dev numbers come from `docs/review/results/agent_tuning_report.md`,
`agent_dev_report.md` and a new no-model probe of the 20 dev worlds (`tools/agent_v2_dev_probe.py` ->
`docs/review/results/agent_v2_dev_probe.json`). The per-item dev model outputs arrived on 26 Nov
(`docs/review/dev_runs/`); what they show is in section 7.

## Verdict in five lines

1. "Agent equals rules" is mainly an **architectural fact**: code decides every level, the ranking and the outcome, code runs every
   critical check of the top two causes, and on dev all four failures of the tuned agent are outcome decisions no model output can reach.
2. The model can move the verdict through exactly two doors: a gated text finding (one cause, capped at Medium) and the choice of
   extra numeric checks (planner, critic). Both are narrow, and on dev the numbers already rank the true cause first on 14 of 14 single-cause items (3 of them text-supported).
3. There are also **real defects** in the one door that is the model's own (text): the code-written queries match 10 of 48 of their
   own cause's artifact templates (latency 0 of 7), the labeler reads only the leader's text, and the planner's own query is dead code.
4. None of these defects could show on dev (3 text items, the decisive artifact found in 3 of 3, the true cause already first in 3 of
   3), which is why tuning never touched them; on held-out the agent cited the decisive artifact on only 3 of 8.
5. v2 fixes the text door behind default-off switches; even if it works, the most it can plausibly add is a few items, so the
   pre-registered fresh-set test (`AGENT_V2_PROTOCOL.md`) will most likely say "not supported". That is the honest expectation.

## 1. Structural cap: who decides what

| decision | owner | where |
|---|---|---|
| outcome class, every level, score, ranking, established causes | code (`decide`) | `src/rca/agent/verdict.py:165-178` (`decide`), `grade` `:99-130`, `outcome_of` `:139-162` |
| shares | code (`attribute`) | `src/rca/agent/graph.py:284-306` |
| re-test status (no drop / not yet confirmable) | code (`retest`) before any model call | `graph.py` `investigate`, `src/rca/agent/retest.py` |
| first checks | code (`core`: funnel x2, change log, cell mix) | `graph.py` `investigate`; `plan_menu.core_ids` |
| every critical check of the top-2 causes | code (`_complete_critical`) | `graph.py:236-242` |
| extra checks | **model** (planner: menu ids only; critic: one suspect, code picks up to 3 checks) | `graph.py:185-233`, `:265-281` |
| text label of one cause | **model**, gated by code (home stage fell >= 5%, two agreeing calls, verbatim quote, dated in window) | `graph.py:245-262`, `nodes.py:195-260` |
| report sentences | model, validated; no effect on outcome, ranking or confidence | `nodes.py` `report` |

**Does a model output change `outcome`, `ranked` or `confidence`?** Yes, but only indirectly and only in two ways. (a) A text finding
becomes the signal `text.<cause>` = supports (`graph.py:150-157` -> `verdict_signals.label_signal:464-479`). It is time-aligned
(weight 2), so it can lift a cause from Low to Medium on its own, never above Medium (`verdict.py:121-123`, `text_only_cap = "Medium"`), and can therefore change
the outcome and the order. The labeler's output **does** reach the verdict; that suspicion was wrong. (b) The checks the planner
and the critic choose add numeric evidence that code labels. Everything else is code. The reporter never changes the verdict.

What this means in the data: on the 40 single-cause held-out items the agent's top-1 equals the rules' on **40 of 40**, with 28%
fewer tool calls (9.4 against 13.1). The checks the planner adds or skips almost never move top-1, because code always runs the
critical checks of the top two causes and the critical signals decide. The agent's only extra pass is one two-cause item (8 of 12
against 7 of 12), the kind of item where an extra check on a third cause can lift it. Abstention is identical (16 of 20 both).
So, yes: **the verdict engine decides from tool evidence, and the model can beat the code only through text-supported items and
the choice of extra checks**. On this benchmark that is a cap of a few items, by design.

## 2. Where a model could help at all

Held-out pass by family, rules / agent (`EVAL_METRICS.md`): single numeric 0.85 / 0.85 (3 of 20 fail each), text-supported 0.75 /
0.75 (2 of 8 fail), two causes 0.58 / 0.67 (5 / 4 of 12 fail), evidence missing 0.50 / 0.50 (4 of 8 fail), transient 1.0, outside
1.0. Two of the failures are undetected worlds that fail for every system.

| family (rules fail) | why the rules fail (from dev, where we can look) | capability a model would need | reachable by the agent today? |
|---|---|---|---|
| single numeric (3) | 2 undetected worlds; on dev GD-03/GD-04 end `not_yet_confirmable` (re-test) with the true cause High and first | none: detection and re-test are code | no |
| text-supported (2) | weak KPI effect: the numbers name the cause only at Medium or not at all | read the ticket or ops note; write a query that finds it; label the challenger, not only the leader | partly (v1 labels the leader only) |
| two causes (5) | second cause stays Low (dev GD-16 price_promo Low rank 2; GD-17 price_promo Low rank 5) | spot a second cause, run its checks, read its text | partly (critic + extra checks; the text step stops after one cause) |
| evidence missing (4) | a cause reaches Medium although its critical source is blanked (dev GD-20 inventory High) | hedge: say "cannot tell" | no: abstention is code; a model veto would break the design that keeps the agent safe (single prompt: abstention 0.30) |
| transient, outside (0) | rules already right | - | - |

On dev the probe shows what the model has to work with (20 worlds, rule-based evidence, no model): the true cause is ranked first
on **14 of 14** single-cause items (11 numeric, 3 text-supported); the four dev failures of the tuned agent (GD-03, GD-04, GD-19, GD-20) are a re-test
result twice, a transient named as latency, and a missing-evidence item named as inventory: all four are code-owned outcomes.
The reachable room is the text-supported and two-cause families, about 7 rule failures in 60 on held-out.

## 3. Did we do something wrong?

Separated into real defects (fixable, our fault) and architectural facts (chosen, with reasons).

**Real defects**

* **D1. The code-written text queries rarely match.** `search_evidence_text` keeps a snippet only if at least half of the query's
  words occur in it verbatim (no stemming; `src/rca/tools/text.py:105-107`, `text_min_term_share = 0.5`). The `dev-final-v1` queries
  have 4-6 words and match **10 of 48** templates of their own cause (`spec/artifacts.toml`): latency **0 of 7**, inventory 1/7,
  ranking 1/7, price_promo 1/8, payment 2/8, delivery 2/6, traffic 3/5. With three relevant artifacts per text-supported incident,
  the chance that at least one is findable is about 0.53 on average (0 for latency). In the probe, the v1 query of a true cause
  returns no snippet in **16 of 22** (true cause, dev world) pairs; the two-word v2 queries in 10 of 22 (most of the rest are
  numeric-only incidents with no relevant text). This is the likeliest reason the agent cited the decisive artifact on only 3 of 8
  held-out text items. It could not show on dev: the v1 query found the decisive artifact on **3 of 3** dev text items.
* **D2. The labeler reads only the leader.** `_labeler` labels the first of the top 3 causes that passes the gate and then returns
  (`graph.py:248-262`). If the leader is wrong, the true cause's text is never read, so text can confirm the leader but never promote
  a challenger. In the probe the true cause passes the gate in 18 of 22 cases, but is not the first gated cause in 2 (both two-cause
  items, the second cause). A test shows it on the hand-made fixture: the inventory note is never shown to v1
  (`tests/unit/test_agent_v2.py::test_v1_reads_text_for_the_leader_only...`).
* **D3. The planner's own query is dead code.** `text:custom` exists in `_resolve` (`graph.py:174-183`) but is never listed in the
  MENU the planner sees (`plan_menu.Menu.available`, `brief.menu_lines`), and even when run its snippets are never labeled (the
  labeler only runs `text:<cause>`). The planner prompt invites a 'query' that cannot change anything. On dev the planner never picked
  `text:custom` (0 of 122 planner calls; it is not offered); the query words themselves are not logged (section 7).

**Architectural facts (by design, not bugs)**

* **A1. Critical completion makes most planner choices irrelevant to top-1** (`graph.py:236-242`): deliberate, so that a missing check
  never blocks High by omission. Measured effect: top-1 identical on 40 of 40.
* **A2. Retrieval has no path to the verdict** (OPUS_REVIEW B1): one `search_docs` call, fixed query without symptoms
  (`plan_menu.py:130-134`), titles only (`brief.py:98-106`); results carry no cause field. H2 (retrieval helps) was null by
  construction: the agent with and without retrieval pass and fail the same 60 items.
* **A3. The traffic-mix text gate** needs the mix-effect signal to support (`nodes.py:198-200`). On dev GD-05 and GD-06 traffic_mix is
  first at Medium through the change log alone, the mix signal is "in between", so the gate stays closed and traffic text is never
  read (also in v2). Kept: it is UC2 safeguard 4.
* **A4. Code owns abstention.** It is why the agent is as safe as the rules (abstention 0.80, high-confidence-wrong 0.10) and the
  single prompt is not (0.30, 0.30). The evidence-missing failures are a verdict-engine rule (a cause reaches Medium although a
  critical source is blank). Fixing that is a rule change that helps both systems equally, so it is not an agent gain.

**Process facts**

* `dev-final-v1` was tuned on dev runs without a document index (OPUS_REVIEW B1/B2); given A2 this did not change accuracy.
* Tuning used 20 items with 3 text items, 3 two-cause and one per abstain family; the tuning surface (first round, planner rule,
  gate, prompt text) never touched the text queries or the labeler's one-cause rule, and the dev items could not reveal D1-D3.

## 4. v2 options, ranked (expected gain x confidence / risk and effort)

| # | change | expected gain (held-out scale) | risk | effort | built? |
|---|---|---|---|---|---|
| 1 | Label the challengers: up to 3 gated candidates in rank order plus the critic's suspect, one multi-cause labeler pair, the same code checks (D2) | 0-2 text items, 0-2 two-cause items | false text findings could lift a wrong cause to Medium, or break a correct abstention (guarded by the gate, agreement, verbatim quote, window, cap) | done | **yes** (`text_mode = candidates`) |
| 2 | Two-word code queries so the tool's 50% rule can match (D1) | most of the text-citation gap (3 of 8 cited -> more); accuracy only where text is decisive | queries were checked against the simulator's template pool, shared by every set: a benchmark-vocabulary fit, disclosed | done | **yes** (`text_queries` in the v2 file) |
| 3 | Offer `text:custom` to the planner and label its snippets (D3) | small; tests whether the model can write a useful query | off-topic snippets cost labeler room | done | **yes** (`custom_query`) |
| 4 | Critic before the text step, its suspect joins the candidates | 0-1 two-cause items | none beyond 1 | done | **yes** (`critic_first`) |
| 5 | Retrieval as a prior: carry the cause of retrieved past incidents into the hint and the candidate list | small; B1 shows the fixed query returns the same traffic_mix titles for every shop-wide incident | biases toward traffic_mix | needs an index change (results carry no cause) | no |
| - | Evidence-missing rule in the verdict engine (A4) | up to 4 items for **both** systems | changes the frozen rules | small | no: not an agent change |

## 5. What was built and tested (offline, fake model only)

* `src/rca/agent/text_v2.py` (candidates, pooled snippets, multi-cause labeler, code checks), hooks in `graph.py` (menu line, critic
  returns its suspect, the v2 branch), `nodes.ask(system=...)`, new `AgentConfig` fields whose defaults are **dropped from
  `to_dict`**, so `dev-final-v1` still hashes `4505867...` and the defaults `ab9dba97...` (pinned by a test).
* Harness system `agent-v2` (`systems/agent.py:run_item_v2`; own investigation ids, refuses a v1 file and vice versa), config tag
  `dev-final-v2`, `tools/agent_config.py --write-v2`, `tools/make_baseline_config.py --system agent-v2`.
* Fresh set: `src/rca/harness/fresh.py` built `eval_b/` here (seed 3303 passed every construction rule first time; root
  `6f96f300d6a9a1d5094d1d8c5f20c0c89a4d32ec113a76b0f7f8797bbac4a34c`; 60 + 60 rows). The generator change (`plan`, `prefix`
  arguments) leaves the dev and held-out output byte-identical. The guard reads the set's tag from its manifest and refuses
  `agent-v2` on `eval/`. `tools/agent_v2_fresh.sh`, `tools/paired_compare_b.py`.
* `tests/unit/test_agent_v2.py`: 15 tests (hashes, config checks, v1 leader-only vs v2 challenger finding, every code check refusing,
  out-of-window, custom query reaching the labeler, critic suspect gated, budget, fresh mix and overlap, seed refusal, guards,
  system/config pairing). Whole unit suite: 1695 passed, 17 skipped; ruff clean.

## 6. Protocol

Pre-registered in `docs/review/AGENT_V2_PROTOCOL.md`: dev-only tuning (at most 3 iterations), freeze `dev-final-v2`, one run each of
rules and agent-v2 (optional v1) on `eval_b`, primary P1 = paired pass-rate difference v2 - rules with the lower bound above 0, harm
guards on abstention and high-confidence-wrong, every result reported.

## 7. What the dev traces show (26 Nov, `docs/review/dev_runs/`, dev only)

Two dev runs of the frozen `dev-final-v1` (trace hash `4505867...`): `runs/dev/agent` (the tuning repeat, several calls served from
the cache) and `runs_review/dev/agent` (the review re-run with the document index). Counted by a script over `items.jsonl`; the
two runs pass and fail the same 16 / 4 items.

| question | run 1 | review run |
|---|---|---|
| planner calls, valid JSON | 60 of 60 | 62 of 62 |
| planner ids rejected as unknown | **36**: 22 evidence ids (`E1`, `E2`: not zoom ids), 14 menu lines copied whole (`price:electronics: price_promo_history`) | **19**: 6 evidence ids, 13 copied menu lines |
| `text:custom` picked | 0 | 0 |
| labeler runs (items) / items with an accepted finding | 6 / 5 | 6 / 5 |
| findings for a cause that was not already top-1 | 0 | 0 |
| text-supported items with the decisive artifact cited | GD-07, GD-14 (2 of 3; GD-06 traffic_mix: labeled, 0 accepted) | same |
| critic suspects | 1 (ranking, on GD-04, ignored by the outcome: re-test) | 2 (ranking, on GD-03 and GD-04) |
| outcomes changed by any model output | 0 | 0 |

What this answers:

* **The planner** writes valid JSON every time but often names something that is not a menu id: up to 36 rejected ids in 60 calls.
  The menu-line copies are now accepted under the v2 switch `lenient_ids` (test `test_v2_accepts_a_menu_line_copied_as_an_id...`);
  the `E<n>` answers stay rejected (guessing a zoom would spend a tool call on a guess). Since critical checks are completed by
  code anyway, these lost picks cost tool calls, not accuracy.
* **The labeler** ran on 6 items and returned a finding on 5 (GD-05, 07, 08, 14, 15), always for the cause already ranked first. It
  never changed an outcome or an order; it only added citations. This is defect D2 in the data.
* **The critic** confirmed on 18-19 of 20 items; its only suspicion (ranking) came on GD-03/GD-04, whose outcome is the re-test's.
* **Which dev items could the text channel change?** None of the four dev failures (GD-03, GD-04 re-test; GD-19 transient; GD-20
  evidence missing): all are code-owned outcomes. The three two-cause items already pass. The only dev gain left for v2 is a
  citation on GD-06 (traffic_mix), and the traffic-mix gate (A3) makes even that unlikely.

**Expectation for the fresh set, stated before any v2 run.** Dev cannot show a v2 accuracy gain: 0 of the 4 dev failures are
reachable. On the fresh set the reachable room is the text-supported and two-cause items the rules fail (about 7 of 60 on the first
set). Best guess: v2 changes the pass count by **0 to +2 items** (point estimate about +1), against a risk of **-1 to -2** if a false
text finding breaks a correct abstention; the citation count on text items should rise (from 3 of 8 towards 6 of 8). A +1 or +2 is
far below the about +9 needed for the lower bound to clear 0, so **P1 will most likely be "not supported"**.
