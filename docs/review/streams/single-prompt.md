# Stream single-prompt: the single-prompt baseline (system id `prompt`, work item W3)

Date 24 Nov 2026, branch `stream/single-prompt` (from `feature/upgrad-endpoints`). Built **offline** against `tests/doubles/fake_llm.py`: no endpoint
call, no `.env`, nothing under `eval/` read (no gold, truth, held-out or dev), no prompt tuned on anything. Few-shot examples come from the 13
scripted incidents of `spec/incidents/checklist.toml`. Departures are in `docs/deviations.md`, "24 Nov 2026 (later): single-prompt baseline".

## What exists

| File | What it holds |
|---|---|
| `src/rca/harness/systems/single_prompt_prompts.py` | **Every prompt, example and knob** in one module. `PromptConfig` is frozen and hashable (`sha256()` equals `rca.harness.guards.config_hash` of its JSON file). `from_dict` refuses unknown keys; `load_config(path, strategy)` reads a flat dev file or the frozen file `tools/make_baseline_config.py` writes (knobs under `prompts`). `python -m rca.harness.systems.single_prompt_prompts --dump` prints the defaults. |
| `src/rca/harness/systems/single_prompt.py` | `async run_item(request)` with `needs_world = True`; the three strategies; the checker that validates every reply; `configure(config, gateway=, out_dir=)`. |
| `src/rca/harness/systems/single_prompt_failures.py` | The failure log: 12 kinds, each mapped to a class of `rca.safety.render.CLASSES`. Writes `failures.jsonl` and `failure_counts.json` into the run folder. |
| `src/rca/harness/run.py`, `src/rca/cli.py` | `rca eval-run --system prompt --strategy a|b|c [--prompt-config cfg.json]`; the registry entry `prompt` was already there. |
| `tools/collect_prompting.py` | Builds `prompting.json` from the dev run folders of the three strategies (feeds `tools/render_prompting_table.py`). |
| `tests/unit/test_single_prompt.py` | 25 offline tests (below). |

**Flow of one item.** The harness hands over `{item_id, split, world, context}` (nothing else is read). Code runs the re-test and the rule-based checklist
(`rule_baseline.checks`, 14 calls on the test fixture, no retrieval, no embeddings), reduces each result to a digest line (`EvidenceBook`, ids E1..En), builds the
prompt (instructions, the seven causes with their mechanism from `spec/causes.toml`, few-shot examples, the incident header with the re-test status, the digest lines) and
calls `Gateway.chat_json` with a checker as its schema. The checker sees **every raw reply**: it runs `rca.safety.jsonfix.validate` (one mechanical repair), then the
semantic checks (outcome in the four harness outcomes, cause in the catalog, confidence High/Medium/Low, 1 to 3 causes, no duplicate, every cause cites at least one
id, every id is in this incident's evidence). An invalid reply is counted and rejected; the gateway re-asks with the reason, inside the call budget. The result is the
harness `SystemOutput`: outcome, ranked causes with level, `steps` = model calls, `tool_calls`, tokens (from the gateway's call log), `trace`.

**Strategies** (`--strategy`; the default and the config knob is `strategy`):

| | Calls | What it does |
|---|---|---|
| a | 1 (up to 3 attempts) | Structured output with the few-shot examples (default CL-01, CL-06, CL-08, CL-10: single cause, two causes, outside the catalog, transient). |
| b | up to 3 samples, at most 4 calls in all | Chain of thought (`reasoning` field first) with self-consistency: the digests in original, reversed and even-then-odd order (temperature is fixed at 0 by the client, so order is the variation); majority vote on (outcome, cause set); stops after 2 when they agree (`early_stop`). |
| c | 2 (up to 4 with retries) | Decomposition: step 1 assesses each of the seven causes (supported, contradicted, no_data, with ids); step 2 decides from the assessments and the evidence. |

**Numbers.** The model states no number. Shares come from `rca.agent.attribution.attribute` over the causes the model named (same footprint as the rule-based baseline);
the confidence level is **model-stated** and `trace.model_stated` says so. `cited_artifacts` is empty (no text tool is run), like the rule-based baseline.

**Failure log** (`failures.jsonl`, rows in the format `tools/render_failure_log.py` reads, plus `kind` and `strategy`; counts in `failure_counts.json`):

| kind | class | meaning |
|---|---|---|
| invalid_json | F4 | not JSON (also after the repair), or repaired by a trailing comma or smart quotes |
| extra_prose | F4 | JSON with text or a fence around it; repaired once and used |
| wrong_keys | F4 | missing, extra or mistyped key; empty or too long cause list; value outside the allowed set |
| unknown_outcome | F4 | an outcome other than the four |
| truncated_or_unseen | F4 | a reply cut off at `max_tokens` (never reached the checker) |
| unknown_cause | F5 | a cause id outside the seven |
| invented_evidence_id | F5 | an evidence id that is not in this incident (`evidence_id` column holds it) |
| uncited_cause | F5 | a cause with no evidence id |
| context_trimmed | F2c | few-shot examples dropped to keep the prompt under `max_prompt_tokens` |
| context_overflow | F2c | does not fit even without examples (or the gateway rejected it); no call made |
| budget_exhausted | F6 | the call limit ended the item |
| no_valid_answer | F4 | every attempt failed; the item is `inconclusive`, `completed = false` |

A fence is stripped by the gateway before the checker sees the reply, so a fenced reply is not counted (it costs nothing). Repaired and retried replies are counted
even when the item ends with an answer: how often a small model needs the retry is part of the finding.

## Tested offline (25 tests, `uv run pytest tests/unit/test_single_prompt.py`)

* each strategy returns a valid `SystemOutput`; a makes 1 call, b stops at 2 agreeing samples or votes over 3, c makes 2 and shows step 1 to step 2;
* text around JSON is repaired once and counted; invalid JSON is re-asked with the reason; wrong keys, unknown cause and unknown outcome are rejected; an invented evidence id is rejected and the retry is told the legal ids; a cause with no evidence is rejected; a cut-off reply is counted as unseen;
* the call count never exceeds 4 for any strategy even when every reply is junk (item answered `inconclusive`, not completed);
* examples are dropped to fit the prompt limit and a prompt that cannot fit makes no call;
* the failure rows render in `rca.safety.render.failure_log_markdown`;
* the system reads only `item_id, split, world, context`; the modules name no `eval/` folder, no truth, no clock and stay under 600 lines;
* the config hash equals the guard's hash of its file, changes with any text, reads the frozen-file shape, refuses unknown keys and out-of-range values; few-shot examples are ids of the 13 scripted incidents and name no gold id;
* CLI options parse; held-out takes only the frozen `--config` and refuses a differing `--strategy` or any `--prompt-config`; the runner writes the item row, the failure log and the strategy folder.

Gates run on this branch: `ruff check src tests tools` clean, `rca spec-check` 18/18, `python -m rca.corpus.audit` 0 of 1000, `freeze --verify` root hash
`b942c929...` unchanged (this stream never touches `eval/`), and 246 tests passed across `test_single_prompt`, `test_cli`, `test_harness_core`, `test_harness_boundary`,
`test_truth_boundary`, `test_harness_integration`, `test_harness_worlds`, `test_harness_judge_report`, `test_harness_gold_freeze`, `test_rule_baseline_unit`, `test_llm_gateway`,
`test_check_docs`, `test_render_docs` and all of `tests/meta`. The full suite (about 10 minutes) was not run in this session.

## Not verified (needs the local session)

* **Nothing here has met the real model.** Whether Qwen3-8B returns the JSON shape, how often it breaks each rule, and whether `response_format` + `max_tokens=600` suit it are unknown. The failure counts are the first measurement.
* **Token sizes.** The pinned Qwen tokenizer (`models/qwen3-8b`) is not installed in the cloud, so `count_tokens` over-counted. The default prompt (4 examples + 14 digests) measured about 3,800 tokens with the over-count; the real count is lower. After `rca setup-model`, rerun `request_tokens` on a real item before trusting `max_prompt_tokens = 6400` and `max_tokens = 600`.
* **The few-shot lines are illustrative** (hand-written from the cards, in the digest format), and strategy b's examples show no `reasoning` field. Both are tuning knobs (`examples`, `prompts.format_b`).
* **No run on a real world.** The offline tests use the hand-made telemetry of `tests/tools_fixture.py` (one apparel fault); the 13 scripted incidents were used to write the examples, not to run the system. A dev run on the 20 dev items is the first end-to-end check of `WorldProvider` + this system.
* **Cost.** Calls per item are expected at 1 to 3 (a), 2 to 4 (b), 2 to 4 (c); the EVAL_PLAN table assumed about 1.2 for the baseline, so the three-strategy dev run is larger than the 480 calls budgeted. Measure it from `llm_calls.db`.
* **Latency, 429s and the response cache** are not exercised; the gateway is built without a `ResponseCache`. For a rerun that must cost nothing, wire one in `single_prompt.Runtime.get_gateway` (held-out must use `held_out=True`).

## Commands for the local session (cloud cannot reach the endpoint)

```bash
git fetch origin stream/single-prompt && git checkout stream/single-prompt
uv sync --group ui && uv run rca setup-model                 # installs the Qwen tokenizer so token counts are exact
uv run python tools/smoke_endpoints.py                        # the endpoint works before any run

# 0. the defaults as a file you can edit (prompts, examples, few_shot, samples, max_tokens, max_prompt_tokens ...)
uv run python -m rca.harness.systems.single_prompt_prompts --dump --strategy a > data/eval/prompt_cfg.json

# 1. a first try of each strategy on 3 dev items; read the failure counts before anything else
for s in a b c; do uv run rca eval-run --split dev --system prompt --strategy $s --limit 3 --fresh; done
cat data/eval/runs/dev/prompt-a/failure_counts.json

# 2. the full dev run of each strategy (20 items; about 20 to 80 calls each); --prompt-config applies your edited file
for s in a b c; do uv run rca eval-run --split dev --system prompt --strategy $s --prompt-config data/eval/prompt_cfg.json --fresh; done

# 3. compare and write down how the small model breaks (Markdown for the report)
uv run python tools/collect_prompting.py                      # writes data/reports/eval/prompting.json
uv run python tools/render_prompting_table.py data/reports/eval/prompting.json docs/review/PROMPTING_TABLE.md
uv run python tools/render_failure_log.py data/eval/runs/dev/prompt-b/failures.jsonl docs/review/FAILURE_LOG_PROMPT.md
```

**Tuning on dev.** Edit only the JSON file: the instruction texts under `prompts` (`system`, `rules`, `format_a`, `format_b`, `assess`, `decide`), the examples (`examples`,
`few_shot` to choose and order them), `samples` (1 to 3), `early_stop`, `max_calls` (0 to 4), `max_tokens`, `max_prompt_tokens`. A rerun with `--fresh` starts the strategy folder
again; without it finished items are skipped, so a changed prompt needs `--fresh`. Tune per strategy, look at `failure_counts.json` first (fix format failures before accuracy),
and pick the strategy with the best dev pass rate whose invalid-output count is acceptable; the choice is Single-prompt baseline.

**Freeze the chosen file** (after the choice, before the held-out run):

```bash
cp data/eval/prompt_cfg.json docs/review/configs/prompt_dev_choice.json     # strategy and every text as chosen
uv run python tools/make_baseline_config.py --system prompt --prompts-file docs/review/configs/prompt_dev_choice.json
# commit docs/review/configs/prompt-frozen-v1.json, then create the tag the script prints (a person does)
uv run rca eval-run --split heldout --system prompt --config docs/review/configs/prompt-frozen-v1.json --confirmed-by "<name>"
```

The held-out run reads its strategy and prompts only from that frozen file; `--strategy` and `--prompt-config` are refused there unless the strategy matches / at all.
