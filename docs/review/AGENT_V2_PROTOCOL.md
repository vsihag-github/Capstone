# Agent v2: pre-registration (written 25 Nov 2026, before any v2 run and before anyone looked at the fresh set)

Synthetic data (simulated shop). This file is the plan; it is committed before the dev tuning of v2 and before the fresh held-out
set is run. Any departure from it is recorded in `docs/deviations.md` with a date and a reason, and named in the report.

## 1. Why a second held-out set

The 60 held-out incidents of `eval/` (tag `eval-frozen-v1`, root `b942c929...`) were run once per system on 25 Nov, and their
per-item failures were read afterwards. Any change informed by that reading must not be scored on them again. v2 is therefore
tuned on the 20 dev incidents only and scored **once** on a fresh set nobody has looked at:

* `eval_b/` built by `python -m rca.harness.fresh` (module `src/rca/harness/fresh.py`): 60 incidents, the first held-out set's
  family mix exactly (20 single numeric, 8 single text-supported, 12 two-cause, 6 outside the catalogue, 6 transient, 8 evidence
  missing), generator seed 3303 (declared list 3303-3306; a seed is refused only for a construction rule, and every refusal is
  in the manifest), change ids RC-9300 to RC-9359 (no overlap with the first set, the corpus or the live range), ids `GB-01..60`.
  Same generator code, same simulator, same scoring code and scoring policy (`spec/scoring_policy.toml`, hash in every config).
* Own manifest and root hash (`eval_b/MANIFEST.json`), own tag `eval-b-frozen-v1` (a person creates it). `eval/` is not read or
  written; the held-out guard reads the set's tag from its manifest and **refuses `agent-v2` on `eval/`**.
* Nobody reads `eval_b/truth/` or any per-item `eval_b` result until every run in section 5 has finished. The cloud session that
  built it printed only counts and the root hash.

## 2. What v2 is (config-gated, default off)

v1 (`dev-final-v1`, hash `4505867...` as loaded, file hash in the tag) is unchanged byte for byte; a test pins both hashes.
v2 is the same graph with these switches on (`tools/agent_config.py --write-v2`, then dev tuning, then frozen as `dev-final-v2`):

| switch | v1 | v2 | what it changes (AGENT_DIAGNOSIS.md) |
|---|---|---|---|
| `text_mode` | `leader` | `candidates` | text is read for up to `text_candidates` (3) gated causes in rank order plus the critic's suspect, not only the first gated cause; one multi-cause labeler pair names a cause per snippet |
| `text_queries` | 4-6 words | 2 words | the text tool keeps a snippet only if half the query's words occur verbatim; the v1 queries match 10 of 48 of their own cause's templates (latency 0 of 7) |
| `custom_query`, planner prompt | off | on | the planner is offered `text:custom` and its own words; the snippets join the labeling pool |
| `critic_first` | off | on | the critic runs before the text step, so its suspect can be text-checked |
| `lenient_ids` | off | on | a planner id copied with its menu text (`price:beauty: price_promo_history`) is cut at ": " instead of rejected (added 26 Nov from the dev traces, before any v2 run; see AGENT_DIAGNOSIS.md section 7) |
| `labeler_snippets`, `reserve_calls` | 3, 2 | 6, 4 | the pooled snippets, and the model calls kept for critic, label pair and reporter |

Unchanged: the verdict engine, thresholds, the stage gate, two-call agreement, verbatim quotes, the text window, text alone capped
at Medium, the 10-call and 20-tool caps, the reporter and validator, retrieval (one hint call, titles only).

## 3. Dev tuning (dev only, bounded)

At most **3 dev iterations** after the untuned v2 run (so at most 4 dev runs of 20). Tunable: `text_queries`, `lenient_ids`, `text_candidates`
(1-3), `labeler_snippets` (3-6), `critic_first`, `custom_query`, and the text of `prompts_v2.labeler_multi` and `prompts.planner`.
Choice rule: highest dev pass rate; ties go to fewer tokens per item; if no iteration beats the untuned v2 run, the untuned v2 is
frozen. The table of iterations goes to `docs/review/results/agent_v2_tuning_report.md` (all iterations, kept or not). Then:
`tools/make_baseline_config.py --system agent-v2 --prompts-file data/agent/agent_v2.json` writes
`docs/review/configs/dev-final-v2.json`; a person tags `dev-final-v2` with its `config_hash`; the hash is copied into section 7 of
this file in the same commit as the tag. The untuned v2 file hashes to `1be8dda65af4cb05473a4cf4d9ca371526698a5668bd7c961a545098243035a6` (was `f567a15f...` before `lenient_ids` was added on 26 Nov)
(as loaded by `rca.agent.prompts.config_hash`).

## 4. Hypotheses, metrics and the decision rule

Unit: the 60 fresh incidents; pairs are the same incident across two systems. Intervals: the paired bootstrap of
`rca.harness.metrics.compare_systems` (95%), with the exact McNemar p-value beside it. **A claim "A beats B" needs the lower bound
of the paired difference above 0.** Every number below is reported whatever it is.

* **P1 (primary).** v2 pass rate > Rule-based baseline pass rate (`passed`, scoring policy as frozen).
* **S1.** v2 top-1 recall on the 28 single-cause items vs rules. **S2.** v2 vs v1 pass rate (isolates the v2 changes; needs the
  optional v1 run). **S3.** v1 vs rules on the fresh set (does the first set's "equal" replicate).
* **Text channel (descriptive).** On the 8 text-supported items: pass, top-1 and artifact cited, per system.
* **Harm guards.** G1 abstained correctly on the 20 abstain items, v2 vs rules; G2 high-confidence-wrong, v2 vs rules. v2 is
  reported as **harmful** on a guard if the paired interval excludes 0 in the wrong direction; a P1 gain with a harmful guard is
  reported as a trade-off, not a win.
* **Cost.** Tokens, model calls and tool calls per item (means), wall time (noted as endpoint-dependent).

**Expected result, stated in advance.** With 60 pairs a gain needs about 0.15 (9 items net) before the lower bound clears 0. The
mechanisms v2 changes touch at most the 8 text-supported items, part of the 12 two-cause items and, as a risk, the 20 abstain
items. The most likely outcome is therefore **P1 not supported** with a small positive point estimate; a null result will be
reported as a null result, and the design fact behind it (the verdict engine owns levels and outcome) stated plainly.

## 5. Runs (one per system, no re-runs)

On the fresh set, in this order, each exactly once with the held-out guard (named confirmation, run lock, write-once cache):
1. `rules` (config `rules-frozen-v1`, unchanged; no model). 2. `agent-v2` (config `dev-final-v2`). 3. Optional, if key time
allows: `agent` v1 (config `dev-final-v1`, unchanged) for S2 and S3. A second run is allowed only for an infrastructure failure
(endpoint down, crash before the first item) and is reported with its reason; an item that errored stays errored.
Comparisons: `tools/paired_compare_b.py` writes `docs/review/results/agent_v2_fresh_comparisons.json` (aggregates only).

## 6. What will be reported

All of section 4 for every system that ran, the dev tuning table, the config hashes, the fresh root hash, the seeds tried, and
any deviation. If v2 does not beat the rules, the report says so in its summary, not only in a table.

## 7. Frozen values (filled in when they exist)

* `eval_b` root hash: `6f96f300d6a9a1d5094d1d8c5f20c0c89a4d32ec113a76b0f7f8797bbac4a34c` (seed 3303, no seed refused; tag `eval-b-frozen-v1` to be created by a person)
* `dev-final-v2` config_hash: `baccfd61c93cef742c93c8f16f6bd67651b75538f0a3a8aa5bf05eed038460a6` (untuned v2, frozen with no tuning iteration; tag `dev-final-v2`)
