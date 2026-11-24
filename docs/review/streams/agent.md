# Stream `agent`: the agent loop (work items W5, W6; tasks T23-T26) — 24 Nov 2026

Branch `stream/agent` (from `feature/upgrad-endpoints` at `553bb96`). Built **offline only**, against the scripted fake model
(`tests/doubles/fake_llm.py`). No endpoint, no `.env`, nothing under `eval/` was read (the freeze check only hashes it), no
prompt was
tuned against any model, and no test uses a gold item. All data is synthetic. Departures are in
[deviations.md](../../deviations.md)
(2026-11-24, "agent loop"). Design: [AGENT_DESIGN.md](../AGENT_DESIGN.md).

## 1. What exists

| File | What it is |
|---|---|
| `src/rca/agent/graph.py` | `investigate(ctx, corpus, gateway, investigation_id, cfg=, rag=)`: the loop, the `Executor` (whitelist, argument validation, repeat block, tool cap, evidence book) and `AgentResult`. Wrapped in `get_tracer().investigation(id, system=, config_hash=, rag=)` |
| `src/rca/agent/nodes.py` | the model nodes: `ask` (guided JSON, `jsonfix.validate`, at most one repair), `plan`, `label` + `gate` (text safeguards), `critic`, `report` (validated, one repair) and their pydantic output schemas |
| `src/rca/agent/prompts.py` | **every prompt** and every knob in one frozen object `AgentConfig`; `load_config` (JSON file via `RCA_AGENT_CONFIG`), `config_hash` (equals `rca.harness.guards.config_hash` of the written file), `write_config`, `without_rag` |
| `src/rca/agent/brief.py` | the code-written brief each stateless node gets: incident facts, hypothesis table, remaining budget, evidence lines (ids and numbers by code, tool text wrapped by `untrusted.wrap`), menu; `fit` cuts it to the node's exact token budget |
| `src/rca/agent/plan_menu.py` | the menu of checks: stable ids (`funnel:<slice>`, `segment:<stage>:<dim>`, `text:<cause>`, `docs`, `zoom:E<n>` ...) with **code-written arguments** (the rule-based windows); runbook order for the code fallback |
| `src/rca/agent/followup.py` | follow-up questions: refusal rules first (no model call), one lookup, cited answer validated by code or an abstention; at most 3 model calls; the verdict never changes |
| `src/rca/harness/systems/agent.py`, `agent_no_rag.py` | harness systems `agent` and `agent-no-rag` (`run_item`, `needs_world`); gateway with call log `<data>/investigator.db` and response cache `<data>/llm_cache.db` (held-out entries flagged) |
| `tools/agent_config.py` | write the default config file, or check a file and print its `config_hash` |
| changed: `src/rca/agent/verdict.py`, `verdict_signals.py` | `decide(..., text=)` takes text labels that the agent's code has gated; a cause supported by text alone is capped at `text_only_cap` (Medium). Without `text` (the rule-based baseline) nothing changes |
| changed: `src/rca/llm/gateway.py` | `Gateway.chat_guided`: one guided-JSON request, unvalidated (the agent validates and allows exactly one repair; `chat_json` allows two re-asks) |

### The loop as built

```
re-test (code) -> first round: the rule-based checks (14 tool calls, rule-based windows) -> [agent only: search_docs once ->
HINTS]
planner (model, <= 3 steps; picks <= 2 menu ids per step, or stop)  -> executor (code) -> verdict.decide (code)
   invalid twice -> next unchecked critical check in runbook order (code)
critical completion (code: unchecked critical checks of the top-2 causes)
labeler (model, one cause whose home stage fell, two calls with the snippet order reversed) -> gate (code) -> decide
critic (model, one call): suspect -> up to 3 more checks of that cause (one revision) -> decide
reporter (model): claims with {placeholders} + evidence ids -> validate_report; one repair; else the template report (live_report)
```

* **Code decides** levels, shares and the outcome (`verdict.decide`, `attribution.attribute`). The model chooses menu ids,
proposes text
  labels (accepted only by code), may ask for one more check of one cause, and writes sentences whose numbers code fills.
* **Budgets.** At most 10 model calls (a step is one call; repairs and gateway retries count;
`CallBudget(limit=cfg.model_calls)`, and
  the config refuses more than 10) and 20 tool calls (a zoom counts). Two calls are kept back for the critic and the reporter
  while
  planning (`reserve_calls`). If the budget still runs out (`BudgetExhausted`), the investigation ends `incomplete` with the
  reason, no
  outcome and no report; the harness scores it `completed: false, cap_hit: true`, outcome `inconclusive`, no ranked cause.
* **Repeats.** A menu id already run is blocked: no tool runs and no planner step is used. A reply that only repeats is allowed
twice
  (`max_free_repeats`), then planning stops. The model call that proposed it still counts toward the hard cap.
* **Text (UC2 safeguards).** A `supports` counts only if (1) the cause's home stage fell at least `stage_gate_min_drop_pct`
(5%) in a
  funnel result (traffic mix: only if `mix.mix_effect_share` supports), (2) both calls agree, (3) the quote is verbatim (at
  least 8
  characters) in the quarantined snippet and the snippet is dated within 60 minutes of the onset; text alone caps a cause at
  Medium.
* **Untrusted text.** Every tool text the model sees (summaries, snippets, document titles, zooms) passes
`untrusted.quarantine` and
  `wrap`; quarantine flags are recorded as `quarantined` events. Ids, statuses and numbers are written by code outside the fence.
* **Fallbacks.** Endpoint down or invalid twice: planner -> runbook order; labeler -> no text label; critic -> confirm;
reporter -> the
  code-written template report. With the model unavailable the agent still finishes with the rule-based result and a template
  report.
* **`planner_only` mode** (`mode="planner_only"`): the model only chooses the next check; labeler, critic and reporter are code (no text
  labels, template report). `planner_rule="runbook"` makes it a zero-call system.
* **agent vs agent-no-rag.** No-rag removes `search_docs` from the whitelist and the menu and drops the HINTS block; everything
else is the
  same object (`without_rag` changes only `docs_hint`). Both systems record the hash of the config **as loaded**, so one frozen
  file
  covers both.

### Prompt sizes (8,192-token window, thinking off)

Each node's prompt budget is `min(prompt_tokens[node], 8192 - 16 - max_tokens[node]) - system tokens` (`brief.prompt_room`);
the brief is
cut to it before the guard sees it, so the guard's trim ladder should never fire. Defaults (design values, **not tuned**):

| node | purpose (seed) | max_tokens | prompt budget | worst case measured offline (fallback over-count, 18-20 tool results in the brief) |
|---|---|---|---|---|
| planner | `extra_checks` | 300 | 3,200 | 2,602 / 2,725 / 2,847 |
| labeler | `extract` | 300 | 2,200 | 465 |
| critic | `other_suspicion` | 300 | 2,600 | 636 |
| reporter | `explain` | 700 | 4,200 | 1,502 |
| followup_plan / followup_answer | as named | 300 / 600 | 2,600 / 3,600 | not measured |

The pinned Qwen tokenizer was not installed in the cloud sandbox, so these counts are the deliberate over-count of
`rca.llm.tokens`;
with `rca setup-model` they will be lower.

## 2. Tested offline (fake model only)

| File | Tests | What they show |
|---|---|---|
| `tests/unit/test_agent_loop.py` | 22 | a well-behaved model: validated report, numbers filled by code, the verdict equals `decide` over the same evidence; duplicate check blocked with no step and no tool call; endless repeats stop; invalid JSON then valid (one repair); invalid twice -> runbook fallback; mechanical repair needs no re-ask; budget exhausted -> `incomplete`, no outcome, no report; report rejected twice -> template; typed number and digits in the uncertainty not shown; planted instruction quarantined, never in a prompt, verdict unchanged; text finding needs agreement, verbatim quote and the gate; gate closed -> no labeler call; text-only cap; planner_only; runbook rule = 0 calls; unreachable model degrades to code; wrong ids, tools off the whitelist and SQL-like arguments rejected; zoom costs a tool call; every prompt within its node budget and the window, temperature 0, `json_object`, thinking off; tool text only inside `<untrusted>`; held-out cache flag on every entry and replay at 0 calls; determinism |
| `tests/unit/test_agent_property.py` | 2 | **1,000 random scripted runs** (random config, random model with 0-90% faults: garbage, empty, huge, cut off, planted instructions, wrong ids, unknown causes, loops, HTTP 429/500/503/400/401): model calls <= 10 and equal to the requests sent, tool calls <= 20, every system prompt from `prompts.py`, every run ends in a defined state (an outcome the verdict engine can produce with a validated report, or `incomplete` with a reason). Distribution in one run: 990 template, 6 model-written, 4 incomplete; calls 0-10. Determinism for every 97th seed |
| `tests/unit/test_agent_systems.py` | 23 | config hash equals the harness hash of the written file; JSON overrides; bad configs refused (more than 10 calls, unknown keys, broken templates ...); no prompt text outside `prompts.py`; **agent and agent-no-rag differ only in document search** (real tiny corpus index: same tools apart from `search_docs`, HINTS only in the agent, same verdict, config differs only in `docs_hint`); harness output validates as `SystemOutput`; incomplete -> not completed, no cause; held-out cache flag; a held-out run must name its config; follow-ups: refusal before any model call, cited answer with code-filled numbers, abstention, typed number refused, limits, one lookup through the whitelist |
| `tests/integration/test_agent_scripted.py` | 39 | the **13 scripted incidents** (`spec/incidents/checklist.toml`, the same worlds as the rule-based test): with a no-op model the agent gives the rule-based outcome and top 3 on all 13; the runbook planner makes 0 calls and matches; an adversarial model keeps the caps and the end states |

Gates run on this branch: `uv run ruff check src tests tools` clean; `uv run rca spec-check` 18/18; `uv run python -m
rca.corpus.audit`
0 of 1000; `uv run python -m rca.harness.freeze --verify` root `b942c9297a4a5122ea72e15b360ae9526c3584007ea230e9cdf445eb26b5ba36`
(unchanged); `tests/meta`, the boundary tests, `test_verdict_engine.py`, `test_rule_baseline_unit.py`, `test_llm_gateway.py`
and the full
unit suite (result in section 5).

## 3. NOT verified (no real model was used)

* **Nothing about quality.** Whether Qwen3-8B follows these prompts, picks useful checks, labels text correctly, writes reports
that pass
  the validator, or beats the baselines (H1-H3) is unknown. The offline tests prove plumbing, budgets, guards and fallbacks only.
* Whether the planner earns its calls: with the default `first_round="checklist"` the agent already has the rule-based evidence; its
  measurable additions are the extra drill-downs, the text path and the report. The no-op model gives exactly the rule-based
  result.
* The real token counts (the tokenizer was absent: over-counts above), the real latency (about 8 calls at about 45 tokens/s),
the cache
  hit behaviour on the endpoint, the Langfuse spans of a real run.
* The text path on real shop text: the scripted backfill writes no text artifacts (`docs/review/streams/s2.md`), so text
findings were
  tested only on the fixture's planted notes.
* The reporter on real model output: the fake model's claims were hand-written. How often a real model's report falls back to the
  template (failure class F5) is a dev measurement.
* `search_docs` hints on the real 1,023-document index (tested on a one-document index with a fake encoder).
* Follow-ups through the UI (`console/plans.py` still answers that follow-ups need the model; wiring `followup.answer` into the
live
  route is not done).
* The live investigation path (`agent/runner.py`, `queue.py`) still runs the rule-based collector; the agent runs through the
harness.

## 4. How the local session runs and tunes it (the user's machine, with `.env`)

Read `docs/HANDOFF.md` first. Tuning is on the **20 dev incidents only**; never `--split heldout` until `dev-final-v1`.

```bash
uv sync --group ui && uv run rca setup-model                      # exact token counts
uv run python tools/smoke_endpoints.py                            # the endpoint answers
uv run python tools/agent_config.py --write data/agent/agent.json # the defaults, to edit
export RCA_AGENT_CONFIG=data/agent/agent.json                     # the agent reads this file (only the keys you change are
needed)
uv run python tools/agent_config.py --check $RCA_AGENT_CONFIG     # valid? prints config_hash

# a first look at a few dev incidents, then the full dev split, both systems (run folders data/eval/runs/dev/<system>/)
uv run --env-file .env rca eval-run --split dev --system agent --limit 3 --fresh
uv run --env-file .env rca eval-run --split dev --system agent --fresh
uv run --env-file .env rca eval-run --split dev --system agent-no-rag --fresh
RCA_LLM_CACHE_MODE=replay uv run rca eval-run --split dev --system agent --fresh   # re-score from the cache at 0 calls
```

Each item row carries `steps` (model calls), `tool_calls`, tokens, `cap_hit` and a `trace` with every node event
(`invalid_output`,
`repeat_only`, `fallback`, `quarantined`, `gate_closed`, `findings`, `template_fallback` ...) and the `config_hash`. Count
failures by event
to see how the small model breaks (F4 invalid output, F5 template fallbacks, F6 caps).

Knobs (all in the one JSON file; every change changes `config_hash`):

| knob | default | what it changes |
|---|---|---|
| `mode` | `full` | `planner_only`: the model only picks checks (the fallback system) |
| `first_round` | `checklist` | `core`: only funnel, change log and cell mix first; the planner chooses the rest |
| `planner_rule` | `model_then_runbook` | `model` (no code fallback) or `runbook` (code order, no planner call) |
| `catalog`, `menu_max` | `top2`, 12 | menu shown by the unresolved top-2 causes, or all |
| `planner_calls`, `calls_per_step`, `max_free_repeats`, `reserve_calls` | 3, 2, 2, 2 | planner budget and how many calls are
kept for critic and reporter |
| `labeler_calls`, `labeler_snippets`, `labeler_agreement`, `stage_gate_min_drop_pct` | 2, 3, true, 5.0 | the text path |
| `critic`, `critic_checks`, `reporter`, `reporter_max_claims` | true, 3, true, 6 | critic and reporter on/off and size |
| `complete_critical`, `docs_hint`, `docs_hints_max`, `evidence_text_chars` | true, true, 3, 160 | code completion, retrieval
hints, brief size |
| `max_tokens`, `prompt_tokens` (per node) | section 1 | the exact output and prompt budgets |
| `prompts` (per node + `repair`), `text_queries` (per cause) | `prompts.py` | the prompt texts and the code-written text searches |

Freezing (after dev, before the held-out run): copy the chosen file, then
`uv run python tools/make_baseline_config.py --system agent --prompts-file data/agent/agent.json` writes
`docs/review/configs/dev-final-v1.json` (the agent config sits under `"prompts"`, which `load_config` reads). A person tags it; the held-out
run then needs **both** `--config docs/review/configs/dev-final-v1.json` (the guard checks its hash) and
`RCA_AGENT_CONFIG=docs/review/configs/dev-final-v1.json` (the agent refuses a held-out run without it). The response cache writes
held-out entries that can never be deleted or changed.

## 5. Results of this session's runs

* `uv run pytest tests/unit tests/meta -m "not owed" -q`: 1,526 passed, 17 skipped, 3 failed on the first full run. All 3 were
caused by
  this branch and are fixed: the env registry lacked `RCA_AGENT_CONFIG` and `RCA_LLM_CACHE_MODE` (`tools/check_env.py`,
  `docs/CONFIGURATION.md`), and two harness tests used `agent` as the example of an unbuilt system (they now use a stand-in). The
  affected files then pass (`test_check_env.py`, `test_harness_core.py`: 103 passed with the docs tests).
* `uv run pytest tests/integration/test_agent_scripted.py -q`: 39 passed (about 4 minutes, mostly building the 13 worlds).
* Integration tests over the changed verdict engine (`test_rule_baseline_scripted.py`, `test_live_report.py`,
`test_agent_collection.py`): 26 passed, 1 xfailed (CL-13, the known strict xfail), so the rule-based baseline is unchanged.
