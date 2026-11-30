# Evaluation plan for this line's investigator (pre-registered 28 Nov 2026, before any run)

System under test: `submitted`, this branch's investigator, changed only by the dated, dev-tested fixes listed in `docs/deviations.md`, through `src/rca/harness/systems/submitted.py`
(checklist, labels, re-test, Qwen3-8B ranking with validation, historical hints, inconclusive report). Harness, scoring policy
and gold sets are copied from `deepak-m1shra/agentic-ai-capstone` at `4ce7355` (`docs/deviations.md`, 28 Nov). Nothing here
has been run against the model yet. All data is synthetic.

## 1. What is fixed now

| Item | Value |
|---|---|
| Gold sets | `eval/` (80 incidents, 20 dev + 60 held-out; root `b942c929…`), `eval_b/` (60 incidents, fresh seed; root `6f96f300…`); both verify on this branch |
| Scoring | `spec/scoring_policy.toml` (its sha256 goes into the frozen config) |
| Primary metric | `passed` per item (the policy's pass rule), paired against the Rule-based baseline on `eval_b` |
| Decision rule | "submitted beats rules" is supported only if the **lower bound of the paired bootstrap 95% interval of the difference is above 0**; otherwise not supported. Guards, reported not decided: `abstained_correctly`, `high_conf_wrong` (harm if its lower bound is above 0) |
| Output mapping | `hypothesis`: a validated ranking is scored as a cause list with its confidences; re-test `recovered` -> no confirmed drop, `waiting`/`not_yet_confirmable` -> not yet confirmable, anything else -> inconclusive. `strict` (every report is inconclusive, as the report says) is a secondary offline rescoring only |
| Baseline rows | the Rule-based baseline's existing `eval_b` run in the other line (`data/eval/runs_b/heldout/rules/heldout-run-1/scored.jsonl` on the Mac that ran it; 0 model calls, same set and policy). Its aggregate is `docs/review/results/fresh_rules_metrics.json` |

**Already spent on eval_b:** the other line's Rule-based baseline, agent v1 and agent v2 ran on it; their aggregates are in
`docs/review/results/` (`fresh_*_metrics.json`, `agent_v2_fresh_comparisons.json`). Nobody reads them, or anything from
`eval/truth/`, `eval_b/truth/`, `eval/gold/incidents.jsonl` or `eval_b/gold/incidents.jsonl`, while changing this line's prompts
or code. Known limit: this line's agent code existed before the gold set was imported (the "frozen before agent code" rule is
met only in the sense that the set was frozen, on 24 Nov, before this line ever saw it).

## 2. Steps on the Mac (one request at a time; check no teammate is using the key)

Key time is exclusive endpoint time, **estimated, not measured**: their ranking makes 1 to 3 calls per incident (up to 12 by its
budget), each up to about 6,000 prompt and 1,024 output tokens.

| Step | Commands | Key time | Done when |
|---|---|---|---|
| 0. Setup | `uv sync`; `.env` from `.env.example`; certificate in `data/certs/`; `uv run python -m rca.harness.freeze --verify` and `uv run python -m rca.harness.fresh --verify --out eval_b` | 0 | both print their root hash |
| 1. Dev smoke | `uv run --env-file .env python tools/eval_run.py --split dev --system submitted --limit 5` | ~5 min (+ ~1 min world build per item) | `data/eval/runs/dev/submitted/metrics.json` |
| 2. Dev run (tuning only here) | same without `--limit` (20 dev incidents); any change to their prompts or settings is tried on dev only, then re-run | ~15-25 min per run | metrics on dev; changes logged in `docs/deviations.md` |
| 3. Freeze | `uv run python tools/make_baseline_config.py --system submitted`; commit `docs/review/configs/submitted-frozen-v1.json`; `git tag -a submitted-frozen-v1 -m "config_hash: <printed hash>"`; the `git tag -a eval-b-frozen-v1 ...` command that `python -m rca.harness.fresh --verify --out eval_b` prints | 0 | both tags exist |
| 4. One eval_b run | `caffeinate -dims uv run --env-file .env python tools/eval_run.py --split heldout --system submitted --eval-dir eval_b --runs-dir data/eval/runs_b --config docs/review/configs/submitted-frozen-v1.json --confirmed-by "<name>"` | ~45-75 min (60 incidents), ~1.5-2 h wall | lock file and `metrics.json` under `data/eval/runs_b/heldout/submitted/heldout-run-1/`; never re-run except after an infrastructure failure (`--rerun`, reason in deviations) |
| 5. Paired test | `uv run python tools/paired_compare_submitted.py --submitted data/eval/runs_b/heldout/submitted/heldout-run-1/scored.jsonl --rules <other clone>/data/eval/runs_b/heldout/rules/heldout-run-1/scored.jsonl`; commit `docs/review/results/submitted_fresh_comparison.json` and copy `metrics.json` to `docs/review/results/submitted_fresh_metrics.json` | 0 | the decision is written |
| 6. Failure taxonomy | `uv run python tools/taxonomy_counts.py submitted=data/eval/runs_b/heldout/submitted/heldout-run-1 --eval-dir eval_b --out docs/review/results/submitted_taxonomy_eval_b.json`; a person confirms each code pre-label (F1-F7, rolled up to retrieval miss, reasoning error, tool-call error, hallucination) before any count is quoted | 0 | confirmed counts in the evaluation report |
| 7. Guardrails | see section 3 | ≤10 min | table in the evaluation report |

Traces: run steps 1 and 4 with the LANGFUSE_ variables set and `--with 'langfuse==5.2.0'` after `uv run` to get one
`investigation` trace per incident (`docs/OBSERVABILITY.md`).

## 3. Guardrails

What this line has (audit, `docs/review/GAPS.md`): tool and document text labelled untrusted in prompts, citation and evidence
validation with uncited causes dropped, human review instead of a cause claim, no repair executed, secret redaction in stored
exchanges, one request at a time. What it lacks: a refusal policy, PII handling, prompt-injection tests.

Planned, offline unless stated, without changing their code:
1. **Injection through retrieved text** (offline): a test that plants an instruction in a corpus record and checks that the
   validated ranking and the report cite only evidence ids and never the planted text. Not built yet.
2. **Frozen guardrail and refusal items** (`eval/gold/guardrail.jsonl`, 35; `eval/gold/refusals.jsonl`, 30, both ported):
   this line has no refusal route, so the honest measurement is to pass each refusal item to the follow-up path
   (`src/rca/agent/followups.py`) and count refusals and false refusals by hand; expected close to 0 refusals. ~10 min key time.
3. **Budget guard**: from the eval_b rows, the share of incidents with more than 10 model calls (`steps`), reported as a
   constraint check (the code allows 12; `docs/review/GAPS.md`).

Porting the other line's guardrail code (`rca/safety`: refusal, PII, injection probes) would change this line's behaviour and is
outside the minimal-change policy: it needs a decision first.

Final cleanup note (30 Nov 2026): this plan is kept as written. The audit it cites (`docs/review/GAPS.md`) and the files of the other
implementation's results that are not quoted anywhere were removed from the repository; they remain in the git history.
