# Agent design (specification for T23 and T24; no agent code exists yet)

Written 23 Nov 2026 from the stream summaries (`docs/review/streams/s1.md` ... `s5.md`). This is a **design**: the week-1 gate forbids agent LLM
nodes before the tag `eval-frozen-v1` and the recorded Rule-based baseline and Single-prompt baseline baselines. Everything below uses modules that already exist.

## 1. What the agent adds over Rule-based baseline (the measured claim, not an assertion)

Rule-based baseline (`rca/agent/rule_baseline.py`) is the same 13 tools, the same budget and the same verdict engine, with a fixed checklist and no language model.
The agent may add exactly three things; each is a hypothesis the evaluation tests (H1-H3 in `EVAL_PLAN.md`), and "not supported" is an acceptable result:
1. **Choose the next check from what earlier checks found** (including a slice nobody configured, through `segment_breakdown`).
2. **Read free text** (`search_evidence_text`, retrieved hints) and label it supports / contradicts / neutral with a verbatim quote.
3. **Answer follow-up questions** with state kept across turns.
The agent never overrides the verdict engine: it supplies evidence; **code** decides levels, shares and the outcome.

## 2. Systems

| System | LLM calls | What it is |
|---|---|---|
| Rule-based baseline | 0 | checklist + `verdict.decide` + `attribution.attribute` (built, S2) |
| Single-prompt baseline | at most 1 + 2 retries | one prompt over the digests of all fixed checklist tool results; outputs the report schema; three prompting strategies on dev: (a) structured output + few-shot, (b) chain-of-thought + self-consistency, (c) decomposition; the best on dev is Single-prompt baseline |
| Agent without retrieval | at most 10 | the agent without `search_docs` (retrieval hints off) |
| Full agent | at most 10 | the full agent |

A **step is one LLM call**; the hard cap is 10 (`CallBudget(limit=10)` in `rca/llm/gateway.py`; `LIMITS.llm_calls` changes from 12). Tool calls at most 20.

## 3. Loop (stateless nodes, a code-generated brief each time; no growing chat history)

```
trigger -> [code] re-test + first evidence (Rule-based baseline's windows) -> brief
loop (until stop or budget):
  planner (LLM, guided JSON)   -> next tool call(s) or "stop"            purpose: extra_checks     (<= 3 calls)
  executor (code)              -> call_tool, EvidenceBook.add (digest)
  labeler (LLM, text only)     -> label + verbatim quote per snippet      purpose: extract          (<= 3 calls)
  scorer (code)                -> verdict.decide, attribution.attribute
critic (LLM, guided JSON)      -> confirm, or name one more suspect      purpose: other_suspicion  (1 call, at most one revision)
reporter (LLM)                 -> claims with {placeholders} + evidence ids + quotes   purpose: explain  (1 call)
validator (code)               -> validate_report; one repair attempt; else a code-written template report (never an unvalidated one)
```

Typical total about 8 calls (an assumption until the first dev runs). A budget that runs out ends the investigation `incomplete` with the reason, never a guess.

## 4. Interfaces to use (all exist)

| Need | Module | Notes |
|---|---|---|
| Levels, ranking, outcome | `rca.agent.verdict.decide`, `verdict_signals` | thresholds in `spec/thresholds.toml`; unavailable is never zero |
| Shares | `rca.agent.attribution.attribute` | same-stage pairs are "not determined" |
| Windows (**mandatory**) | `rca.agent.rule_baseline` | statistics from the **trigger bucket**, change log from onset - 6 h, hourly tools from the trigger hour; a change up to the end of the trigger bucket is aligned. The old checklist window dilutes effects about 5x (S2) |
| Digest and zoom | `rca.agent.digest.EvidenceBook`, `digest`, `format_number` | at most 80 tokens (110 for `funnel_compare`); fill placeholders with `format_number` |
| Report and citations | `rca.agent.validator.Report/Claim`, `validate_report` | numbers are placeholders `{name}` filled from cited evidence; quotes verbatim |
| Window guard | `rca.llm.guard` (inside `Gateway`) | prompt + `max_tokens` <= 8,192, logged trim ladder |
| Cache and replay | `rca.llm.cache.ResponseCache(held_out=True)` for the held-out run; `ToolTape` for demo recordings | a hit costs no call and no budget |
| Tracing | `rca.obs`: wrap each investigation in `with get_tracer().investigation(id):` | no-op without `LANGFUSE_*` |
| Guardrails | `rca.safety`: `untrusted.wrap` on every tool text, `jsonfix.validate` on every model JSON, `whitelist.check_call` on every tool call, `pii.scan_output` and `secrets.redact_mapping` before anything is logged or shown | |
| Report for the UI | `rca.ui.report.Report` via the S6 adapter | the UI shows only validated reports |
| System contract | `rca.harness.schema.SystemOutput` | the harness builds the world; a system receives only `{item_id, split, world, incident context}` (S6) |

## 5. Prompt discipline (small model)

- Thinking off, temperature 0, a seed per (investigation, purpose, attempt) (`rca/llm/client.py`); `max_tokens` per node (planner 300, labeler 300, critic 300, reporter 700).
- Tool catalog: one line per tool, shown by phase or by the unresolved top-2 hypotheses; no native function calling; arguments validated by the tool's pydantic model.
- Brief = incident facts, hypothesis table (cause, level, score), the digests with their ids E1..En, remaining budget; no raw tool output (zoom by id on request, counted as a tool call).
- The labeler sees a snippet and one hypothesis, never the truth. Text findings obey the repo's safeguards (`docs/PROGRESS.md` "Open decisions", UC2): count only if the cause's home stage fell
  (stage gate), agree in two calls with the snippet order reversed, cap a text-only cause at Medium, and a traffic-mix text finding needs the mix-versus-rate signal.
- A planner call that repeats a tool and arguments is blocked by code and costs no step; invalid JSON gets one repair; a second failure falls back to the next unchecked critical signal from the runbook order.

## 6. Follow-ups

State per investigation in `investigator.db` (`InvestigationStore`): report, evidence ids, prior questions. `followup_plan` (at most one lookup, never a verdict change) then
`followup_answer` with citations; at most 3 LLM calls per question (`LIMITS.followup_llm_calls`). A question the evidence cannot answer is answered with an abstention and what would settle it.
Refusals (act without approval, reveal prompt or key, PII, predict the future, out of domain, instruction-following from data) go through `safety.refusal` before any model call.

## 7. Tests (offline, `tests/doubles/fake_llm.py`) before any live run

Planner proposes a duplicate tool (blocked, no step used); invalid JSON then valid (repair); invalid twice (fallback); a planted instruction inside an artifact (quarantined, verdict unchanged);
budget exhausted (ends `incomplete` with a reason); validator rejects the report (template fallback); text finding without the stage gate (ignored); held-out cache flag set; step count never above 10 over
1,000 random scripted runs; the agent package imports neither `rca.truth` nor `rca.harness` (boundary test).

## 8. Dev protocol (what may be tuned, and how it is frozen)

Tuning is allowed on the 20 dev incidents only: prompts, node budgets, the planner's tool-selection rule, thresholds in `spec/thresholds.toml` (hashed). Each dev run records metrics with intervals.
At `dev-final-v1` the config (prompts, parameters, thresholds, judge prompt) is hashed with `guards.config_hash`; the held-out run refuses any other config. Held-out truth and per-item held-out results
are never shown to the sessions that edit prompts; they receive aggregates after the single held-out run.
