# Agent on the 20 dev items, untuned (measurement, not tuning)

Data: synthetic (simulated shop); not real-world accuracy. Split: dev, n = 20. Not committed.
Agent config: `data/agent/agent.json` = the defaults (byte-identical to `tools/agent_config.py --write`), config_hash `ab9dba97cec135bd33dfabec93bc3a6bc0c6d511552fface21f4f44ec3df91c0`.
Untuned single-prompt strategy a frozen as `docs/review/configs/prompt_dev_choice.json` / `prompt-frozen-v1.json`, config_hash `6db1bbff81921aa3367207989c24ff8546db42005697a01db804318ca958b0a2` (not tagged).
Intervals are the 95% bounds written in metrics.json (low-high).

## Side by side

| metric | single prompt, strategy a (earlier run) | agent | agent without retrieval |
|---|---|---|---|
| n_items / n_errored | 20 / - | 20 / 0 | 20 / 0 |
| pass_rate | 0.80 | 0.70 (0.50-0.90) = 14/20 | 0.70 (0.50-0.90) = 14/20 |
| outcome_accuracy | 0.85 | 0.80 (0.60-0.95) = 16/20 | 0.80 (0.60-0.95) = 16/20 |
| top1_recall_single | 14/14 | 0.857 (0.643-1.0) = 12/14 | 0.857 (0.643-1.0) = 12/14 |
| top3_recall_compound | - | 0.333 (0.0-1.0) = 1/3 | 0.333 (0.0-1.0) = 1/3 |
| abstention_precision | - | 0.333 (1/3) | 0.333 (1/3) |
| abstention_recall | 0.0 | 0.333 (1/3) | 0.333 (1/3) |
| high_confidence_wrong_rate | 0.20 | 0.15 (0.0-0.30) = 3/20 | 0.15 (0.0-0.30) = 3/20 |
| tool_calls_mean | - | 18.3 | 18.15 |
| tokens_per_item_mean | 3,185 | 10,735 | 10,598 |
| wall_seconds_mean per item (sum of item times) | - | 20.0 s | 22.0 s |
| wall time of the eval-run command | - | 10 min 18 s | 10 min 55 s |

Single-prompt figures are the ones you gave me from your earlier run; I did not re-run it. Blank (-) = not given.

## Dev items that did not pass (ids and outcome names only)

Same six items fail in both agent runs.

| item | family | expected outcome | agent outcome | agent-no-rag outcome | note |
|---|---|---|---|---|---|
| GD-03 | single_numeric | cause_list | not_yet_confirmable | not_yet_confirmable | no confidence given |
| GD-04 | single_numeric | cause_list | not_yet_confirmable | not_yet_confirmable | no confidence given |
| GD-16 | compound | cause_list | cause_list (High) | cause_list (High) | outcome right, item fails; counted high-confidence wrong |
| GD-17 | compound | cause_list | cause_list (High) | cause_list (High) | outcome right, item fails; counted high-confidence wrong |
| GD-19 | transient | no_confirmed_drop | cause_list (Medium) | cause_list (Medium) | |
| GD-20 | missing | inconclusive | cause_list (High) | cause_list (High) | counted high-confidence wrong |

Passed: GD-01, 02, 05-15, 18 (GD-18 "outside" correctly returns inconclusive).

## Per item: steps / tool calls / tokens (prompt + completion)

| item | agent steps | calls | tokens | agent-no-rag steps | calls | tokens |
|---|---|---|---|---|---|---|
| GD-01 | 3 | 20 | 9,793 | 5 | 19 | 9,752 |
| GD-02 | 3 | 20 | 12,117 | 5 | 20 | 9,860 |
| GD-03 | 1 | 18 | 9,012 | 5 | 18 | 9,010 |
| GD-04 | 6 | 19 | 11,439 | 6 | 19 | 11,400 |
| GD-05 | 5 | 18 | 8,553 | 5 | 18 | 8,553 |
| GD-06 | 6 | 14 | 9,894 | 6 | 14 | 9,894 |
| GD-07 | 7 | 17 | 11,556 | 7 | 17 | 11,556 |
| GD-08 | 7 | 15 | 11,509 | 7 | 15 | 11,493 |
| GD-09 | 5 | 18 | 9,296 | 5 | 16 | 8,984 |
| GD-10 | 6 | 20 | 11,985 | 6 | 20 | 11,985 |
| GD-11 | 6 | 17 | 11,811 | 6 | 17 | 11,811 |
| GD-12 | 5 | 19 | 9,847 | 5 | 19 | 9,847 |
| GD-13 | 7 | 18 | 14,354 | 7 | 18 | 14,354 |
| GD-14 | 6 | 18 | 9,926 | 6 | 18 | 9,926 |
| GD-15 | 5 | 20 | 10,133 | 5 | 20 | 10,133 |
| GD-16 | 5 | 20 | 9,847 | 5 | 20 | 9,847 |
| GD-17 | 7 | 17 | 14,281 | 7 | 17 | 14,281 |
| GD-18 | 5 | 20 | 9,707 | 5 | 20 | 9,707 |
| GD-19 | 5 | 19 | 9,561 | 5 | 19 | 9,503 |
| GD-20 | 5 | 19 | 10,072 | 5 | 19 | 10,068 |

Other metrics (both runs identical): detection_rate 1.0, completion_within_budget 1.0, tool_calls_p90 20 (cap 20 calls), alert delay mean 17.5 min. Compound share MAE 0.149 (n = 3; within tolerance for 1 of 3).

## What 20 items can and cannot say

**Agent (with retrieval).** It passes 14/20 and gets the outcome right on 16/20. Against single prompt strategy a (16/20 pass, 14/14 top-1) it is lower on pass rate and top-1 and about 3.4 times more expensive per item (about 10.7k tokens vs 3.2k), so on these 20 items it has not shown a gain. Its one visible difference is abstention: abstention recall is 1/3 (the "outside" item GD-18) against strategy a's 0.0. But it also abstains wrongly on two single-cause items (GD-03, GD-04), and it fails the transient and missing-evidence items by naming a cause list, one of them with High confidence. The interval on pass rate is 0.50-0.90, which contains the single-prompt 0.80. The difference between the two systems is 2 items. Each family has 1-3 items (one each for transient, missing and outside), so no family-level statement holds; these are individual cases. These are dev items, and the same dev items chose strategy a, so the single prompt's 0.80 is, if anything, slightly optimistic relative to the untuned agent, which has not been tuned on them. Nothing here predicts held-out performance.

**Agent without retrieval.** Pass rate, outcome accuracy, top-1, abstention and high-confidence-wrong are identical to the agent with retrieval, and the same six items fail. Per-item token counts are identical for 12 of 20 items (they differ for GD-01, 02, 03, 04, 08, 09, 19, 20) and tool calls differ only for GD-01 and GD-09. So 20 items show no benefit from retrieval, but this should not be read as "retrieval does not help": it is equally consistent with retrieval being rarely used on these items, or with the items not needing it (the three text items GD-06, 07, 14 pass in both). The run-to-run differences in steps (GD-01, 02, 03) show that some variation is not controlled, and I ran each system once, so I cannot separate retrieval from model noise. A difference of one item is within that noise. This ablation cannot support any claim about retrieval either way.

Process notes: `docs/review/configs/prompt_dev_choice.json` and `prompt-frozen-v1.json` existed untracked and were overwritten by Step 1 (the old dev_choice differed from strategy a; a copy is in the session scratchpad). `data/agent/agent.json` already existed and equalled the defaults, so `--write` refused and I used it unchanged.
