# Overnight job for the session on the user's Mac (25 Nov 2026)

Status: written on 24 Nov 2026 (night); phase 1 was run by the local session on 25 Nov before this file was pasted (result in `docs/EVAL_METRICS.md`: three tuning iterations did not change abstention; use the untuned strategy a config), phases 2 and 3 were not started. Original status: written on 24 Nov 2026 (night) for the Claude Code session that runs on the user's Mac with the real `.env`. All runs below are on the **dev** split only. Nothing here is a held-out run, a tag, a commit or a code change. All data is synthetic.

## Rules (same as before, repeated because nobody is awake to correct you)

- Never read, print or `cat` `.env`, a key or a certificate. TLS verification stays on.
- Do not open anything under `eval/` and do not open any held-out run folder (`data/eval/runs/heldout/`). Dev run folders (`data/eval/runs/dev/`) may be read for diagnosis; print ids and kinds, never card text.
- Do **not** run `git commit`, `git push`, `git pull`, `git tag`, or any held-out command (`--split heldout`). The user does git and the tags in the morning.
- Edit only `data/eval/prompt_cfg.json` (prompt texts; few-shot choice or order). Create only the files named below. Do not edit source code, docs or configs otherwise.
- One model request at a time: before every run check `pgrep -fl "rca eval-run"` shows nothing. Never run two runs at once.
- If any command fails with a certificate, 401, 403, 429, 400 or connection message: **stop everything**, write the verbatim line and what had finished into the report (section 5), and wait. Do not retry in a loop and do not sleep-poll. The shared key may be in use by a teammate.
- If a run does not finish within 40 minutes, stop it (Ctrl-C is fine for a dev run), write what happened in the report, and continue with the next phase only if the endpoint still answers (`uv run python tools/smoke_endpoints.py`).

## Phase 1: tune the single-prompt baseline, strategy a, on dev (at most 3 iterations)

Strategy a (structured output with few-shot) is the best of the three on dev (pass rate 0.80, 14 of 14 single-cause items right, 0 invalid outputs). Its flaw is that it never abstains, so it fails the dev items GD-16, GD-18, GD-19 and GD-20 (two causes, outside the catalogue, transient, evidence missing). Fix that by editing prompt text only.

Per iteration:
1. Edit only the prompt texts (and, if needed, which few-shot examples and their order) in `data/eval/prompt_cfg.json`. Let the model return the abstain outcomes when the evidence supports them: no confirmed drop after the re-test, inconclusive when the critical tool's evidence is missing or the cause is outside the seven causes, and a second cause when the evidence shows one; and state confidence honestly. Do not name any item, and do not copy dev card text into a prompt. Few-shot examples come only from `spec/incidents/checklist.toml`.
2. Run `uv run --env-file .env rca eval-run --split dev --system prompt --strategy a --prompt-config data/eval/prompt_cfg.json --fresh`.
3. Read `data/eval/runs/dev/prompt-a/metrics.json` and `failure_counts.json`. Record a row: iteration, one-line change, pass_rate, outcome_accuracy, top1_recall_single, top3_recall_compound, abstention_precision, abstention_recall, high_confidence_wrong_rate, invalid outputs, tokens_per_item_mean.

Keep a change only if `top1_recall_single` stays 14 of 14, the invalid-output count stays 0 and the pass rate does not drop. Stop early if an iteration reaches pass_rate >= 0.90 with high_confidence_wrong_rate <= 0.20. After the last iteration restore the best file and run:

```bash
cp data/eval/prompt_cfg.json docs/review/configs/prompt_dev_choice.json
uv run python tools/make_baseline_config.py --system prompt --prompts-file docs/review/configs/prompt_dev_choice.json
```

and keep the printed `config_hash` and the two printed commands for the report. Do not create the tag and do not run the held-out command.

## Phase 2: the agent on all 20 dev items, untuned (a measurement, not tuning)

Only after phase 1 is finished (or stopped by an error you reported).

```bash
mkdir -p data/agent && uv run python tools/agent_config.py --write data/agent/agent.json
export RCA_AGENT_CONFIG=data/agent/agent.json
uv run python tools/agent_config.py --check $RCA_AGENT_CONFIG
uv run --env-file .env rca eval-run --split dev --system agent --fresh
uv run --env-file .env rca eval-run --split dev --system agent-no-rag --fresh
```

For each of the two runs read `metrics.json` and report: n_items, n_errored, pass_rate, outcome_accuracy, top1_recall_single, top3_recall_compound, abstention_precision, abstention_recall, high_confidence_wrong_rate, tool_calls_mean, tokens_per_item_mean, wall time; the dev item ids that did not pass with the outcome the system gave (ids and outcome names only); and per item the steps, tool calls and tokens if `items.jsonl` has them. Do not change the agent config between the two runs. Do not tune anything.

## Phase 3: the report

Write `docs/review/results/overnight_dev_report.md` (a new file; do not commit it) with: the start and end time; the phase 1 iteration table and which iteration was kept; the printed config hash and commands; the phase 2 tables for `agent` and `agent-no-rag`; a side-by-side dev table of the three systems that exist on dev (rule-based baseline from `docs/review/s6/rules_dev_final_gold/metrics.json` is the old gold run, so label it "dev run of 23 Nov, before the scoring policy"; single prompt strategy a, final; agent; agent without retrieval); every error line verbatim; what you could not do. Add one honest paragraph per system on what the numbers can and cannot say with 20 items (wide intervals). Then print the same report in your final reply and wait. Do nothing else.
