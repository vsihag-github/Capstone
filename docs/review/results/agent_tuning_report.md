# Agent tuning on the 20 dev items (5 iterations, dev only)

Data: synthetic (simulated shop); not real-world accuracy. Split: dev, n = 20, system `agent`, one run per iteration, no held-out run. Only `data/agent/agent.json` was edited. Not committed or tagged.
`text_only_cap` (suggested in step 2) is a verdict-engine threshold in `src/rca/core/spec/`, not a key of the agent file, so by the rules it was not tuned.

## Table

Changes are cumulative where marked "kept"; a rejected change was undone before the next iteration.

| # | change (relative to the best so far) | kept? | pass | outcome | top-1 single | top-3 compound | abst. prec / rec | high-conf-wrong | tool calls mean | tokens / item | wall time (command) | items failing |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | untuned defaults | - | 0.70 | 0.80 | 12/14 | 1/3 | 0.33 / 0.33 | 0.15 | 18.3 | 10,735 | 10 m 18 s | GD-03, 04, 16, 17, 19, 20 |
| 1 | planner_rule "model_then_runbook" -> "model" | kept (same quality, fewer tokens) | 0.70 | 0.80 | 12/14 | 1/3 | 0.33 / 0.33 | 0.15 | 18.2 | 10,479 | 6 m 12 s | GD-03, 04, 16, 17, 19, 20 |
| 2 | stage_gate_min_drop_pct 5 -> 10 | rejected (no change, tokens not lower) | 0.70 | 0.80 | 12/14 | 1/3 | 0.33 / 0.33 | 0.15 | 18.25 | 10,482 | 5 m 21 s | GD-03, 04, 16, 17, 19, 20 |
| 3 | first_round "checklist" -> "core" (gate back to 5) | **kept (best)** | **0.80** | 0.80 | 12/14 | **3/3** | 0.33 / 0.33 | **0.05** | **9.05** | **6,989** | 11 m 32 s | GD-03, 04, 19, 20 |
| 4 | planner and labeler prompt text: prefer checks that settle the top two causes; labeler treats text about another part of the shop, stage or period as neutral | rejected (same quality, more tokens) | 0.80 | 0.80 | 12/14 | 3/3 | 0.33 / 0.33 | 0.05 | 9.5 | 7,604 | 9 m 22 s | GD-03, 04, 19, 20 |
| 5 | best combination = iteration 3 config, run again | confirms 3 | 0.80 | 0.80 | 12/14 | 3/3 | 0.33 / 0.33 | 0.05 | 9.1 | 6,999 | 4 m 59 s | GD-03, 04, 19, 20 |

Wall time is the whole `eval-run` command and varies a lot with the API's speed (5 to 11.5 minutes for nearly the same amount of work), so do not use it to compare iterations. Iteration 3 made the fewest tool calls yet had the slowest command, which shows the API latency, not the agent, dominated wall time.
Failing items by outcome name in iterations 3 to 5: GD-03 and GD-04 `not_yet_confirmable` (expected `cause_list`), GD-19 `cause_list` at Medium (expected `no_confirmed_drop`), GD-20 `cause_list` at High (expected `inconclusive`).

## Final dev numbers (kept config = iteration 3; iteration 5 is the repeat run)

Config file `data/agent/agent.json` (first_round core, planner_rule model, everything else default). `agent_config.py --check` hash `4505867973c78d06267df31c6b2e38e7151353bc31b08b3c395789604cf0ef14`; the frozen file `docs/review/configs/dev-final-v1.json` has config_hash `1013ccedd3f38dc090c2a72d2fee58733704e008735357acc6f582813652ffd4` (not tagged).

| | untuned | tuned (repeat run, iteration 5) | iteration 3 |
|---|---|---|---|
| pass_rate | 0.70 (0.50-0.90) | 0.80 (0.60-0.95) = 16/20 | 0.80 |
| outcome_accuracy | 0.80 | 0.80 (0.60-0.95) | 0.80 |
| top1_recall_single | 12/14 | 12/14 | 12/14 |
| top3_recall_compound | 1/3 | 3/3 | 3/3 |
| abstention precision / recall | 0.33 / 0.33 | 0.33 / 0.33 | 0.33 / 0.33 |
| high_confidence_wrong_rate | 0.15 | 0.05 (0.0-0.15) = 1/20 | 0.05 |
| tool_calls_mean | 18.3 | 9.1 | 9.05 |
| tokens_per_item_mean | 10,735 | 6,999 (6,606-7,396) | 6,989 |

For reference, single prompt strategy a on dev (your figures): pass 0.80, outcome 0.85, top-1 14/14, abstention recall 0.0, high-confidence-wrong 0.20, 3,185 tokens/item.

## What changed, what did not, and how far to trust it

One change helped: starting each investigation with the three core checks (funnel, change log, traffic mix) instead of the 14-check checklist, with the model choosing the rest. It halved tool calls (18.3 to about 9), cut tokens by about 35% (10.7k to 7.0k per item), fixed the two compound items that were High but failing (GD-16, GD-17), took top-3 compound recall from 1/3 to 3/3 and the high-confidence-wrong rate from 0.15 to 0.05. The planner rule "model" saved about 2% of tokens and changed nothing else. The stage gate at 10 did nothing on these items, and the rewritten planner and labeler prompts gave the same pass list at higher cost, so both were dropped. What did not move at all: the same four items fail in every run from iteration 3 on, and all of the six originals fail the same way in iterations 0 to 2. GD-03 and GD-04 still end `not_yet_confirmable`, GD-19 (transient) and GD-20 (missing evidence) still get a cause list, and abstention is 1/3 precision and recall in all six runs, so the agent still barely abstains where it should; neither a planner setting nor a prompt text changed that. That is expected: the verdict engine owns levels and outcome, and the tuning surface only changes which checks run and how text is labeled. There is no evidence that any knob here can fix those four items. Overfitting risk is real: 20 items, one run per setting, 1-3 items per family. The gain from 0.70 to 0.80 is two items (GD-16, GD-17), the 95% intervals overlap completely (0.50-0.90 and 0.60-0.95), and the pass rate equals the single prompt's 0.80, so I cannot claim the tuned agent is better than the single prompt on accuracy; its clear advantage in this data is cost against the untuned agent, though still about 2.2 times the single prompt's tokens (7.0k vs 3.2k), and a slightly lower high-confidence-wrong rate (0.05 vs 0.20, one item against four). The repeat run (iteration 5) matched iteration 3 exactly on which items fail, which is some evidence the gain is not one lucky run, but it is one repeat and the model has some run-to-run variation (visible in untuned step counts). I chose among six settings by looking at the same 20 items I report on, so the numbers are optimistic; the held-out set is the only honest test, and I did not touch it.
