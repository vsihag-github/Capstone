# What did we do to compensate for a small model?

Status: mechanisms **written from the design and the code** (built and unit-tested offline); measured effects **pending results** unless a
cell says otherwise. This is the graded section of the Track B template. All data is synthetic. No effect below is claimed until its AUTO block
renders a number from an artifact; a mechanism that is design only is marked so.

## 1. The model and its weaknesses

The only generative model in the evaluated system is **Qwen3-8B** behind a shared endpoint: 8,192 tokens for prompt plus answer, at most 1,024 answer
tokens, one active request per key, 60 requests a minute (`docs/review/ENDPOINT_CHECK.md`, `docs/MODEL_CARD.md`). Decode speed was measured at about 45
tokens per second (EVAL_PLAN Appendix B). We expect an 8B model with this window to:

| Weakness | What goes wrong |
|---|---|
| W1 does arithmetic and comparison badly | wrong percentages, wrong ranking |
| W2 loses the thread as the prompt grows | forgets an earlier result; contexts of 8,192 tokens fill fast, and numbers cost about one token per digit |
| W3 misreads or over-reads evidence | calls a neutral log line "supporting" |
| W4 breaks the output format | invalid JSON, wrong keys, extra prose |
| W5 invents support | a quote that is not in the evidence, an id that does not exist |
| W6 loops or wanders | repeats a tool call, never stops |
| W7 is steered by text it reads | a planted instruction in a ticket or document |
| W8 is slow and shared | one request at a time, so every extra call costs minutes of team time |

## 2. One row per mechanism

"Built" means the code exists and its unit tests pass; "design only" means the agent loop that would call it is not written yet (the agent is blocked
by the freeze tag; see `docs/review/AGENT_DESIGN.md`). Measured effects are in section 3 and are **never typed here**.

| # | Mechanism | Weakness it addresses | Where in the code | How it is tested | State |
|---|---|---|---|---|---|
| M1 | **Code computes every number**; the model writes sentences with `{placeholders}` that code fills from cited evidence | W1, W5 | `src/rca/agent/validator.py`; numbers from `rca.tools`, formatted by `rca.agent.digest.format_number` | `tests/unit/test_validator_citations.py` (114 tests; 100 of 100 seeded defects caught, 0 false alarms in 100 clean reports: `streams/s2.md`) | built |
| M2 | **Verdict engine**: confidence level, ranking, tie order and outcome are rules over labelled evidence; unavailable evidence is never zero | W1, W3 | `src/rca/agent/verdict.py`, `verdict_signals.py`; Rule-based baseline (`rule_baseline.py`) is the same engine with 0 model calls | `tests/unit/test_verdict_engine.py` (101 tests incl. monotonicity over 3,000 random label vectors); `tests/integration/test_rule_baseline_scripted.py` (12 of 13 scripted incidents meet their pass rule; CL-13 `xfail`) | built |
| M3 | **Attribution estimator**: explained share per cause from stage footprints, Shapley split; same-stage pairs "not determined" | W1 | `src/rca/agent/attribution.py` | `tests/unit/test_attribution_estimator.py` (10 tests); share MAE 0.067 and dominant-cause accuracy 15/16 on a 20-pair grid, **one seed, true cause set given, no interval** (`streams/s2.md`) | built |
| M4 | **Digest reducer**: each tool result becomes one line of at most 80 tokens (110 for `funnel_compare`) with every quotable number kept verbatim; `evidence(id)` returns the full object | W2 | `src/rca/agent/digest.py` (`digest`, `EvidenceBook`) | `tests/unit/test_digest.py`: budget holds in the worst case, every claim number survives, zoom returns the full object; digest tokens min 15, median 56.5, p90 80, max 109 on 48 records (`streams/s4.md`) | built |
| M5 | **Exact token counting and a pre-flight guard**: Qwen3-8B tokenizer plus 17 tokens of template overhead; prompt + `max_tokens` + 16 must be at most 8,192, else trim by a logged ladder, shrink `max_tokens`, or reject | W2, W8 | `src/rca/llm/tokens.py`, `src/rca/llm/guard.py`, hook in `src/rca/llm/gateway.py` | `tests/unit/test_llm_tokens.py`; `tests/unit/test_guard.py` (1,000 random prompt sets never over the window); the old estimate undercounted JSON by 40-47% (`ENDPOINT_CHECK.md`) | built |
| M6 | **Guided JSON with validation and one repair**: `response_format=json_object`, validate against a pydantic model, mechanical repair that never invents content, one re-ask, then a code-written fallback | W4 | `src/rca/llm/gateway.py` (`chat_json`), `src/rca/safety/jsonfix.py` | `tests/unit/test_safety.py` (`test_repairable_outputs_validate`, `test_repair_never_invents_content`, `test_wrong_type_is_reported_with_the_field`); `tests/unit/test_llm_gateway.py::test_malformed_and_truncated_json_retry_counts` | built (the fallback path belongs to the agent: design only) |
| M7 | **Citation validator and verbatim quotes**: a claim needs an evidence id that exists in this investigation and a quote that occurs word for word; a report that fails gets one repair, else a code-written template report, never an unvalidated one | W5 | `src/rca/agent/validator.py` | `tests/unit/test_validator_citations.py` | built (the repair loop is design only) |
| M8 | **Response cache and replay**: SHA-256 of the canonical request; a hit costs no call and no budget; held-out entries cannot be deleted | W8 | `src/rca/llm/cache.py` | `tests/unit/test_cache.py` (replay costs 0 calls; a changed prompt misses; a resumed run pays only for unfinished calls) | built |
| M9 | **Step and tool caps and a repeat blocker**: at most 10 LLM calls (a step is one call) and 20 tool calls; a planner call that repeats a tool with the same arguments is blocked by code and costs no step | W6, W8 | `CallBudget` and `LIMITS` in `src/rca/llm/gateway.py` and `src/rca/core/constants.py`; `STEP_CAP` in `src/rca/harness/schema.py` | `tests/unit/test_llm_gateway.py` (budget exhausted); the repeat blocker has **no test yet** | caps built; repeat blocker **design only** |
| M10 | **Abstention**: the outcome rule ends in "inconclusive", "no confirmed drop" or "not yet confirmable" instead of a guess; same-stage shares are "not determined" | W3, W5 | `src/rca/agent/verdict.py` (outcome rule) | `tests/unit/test_verdict_engine.py`; CL-08, CL-09, CL-10 in the scripted run | built |
| M11 | **Critic node**: one extra model call that confirms the ranking or names one more suspect, at most one revision | W3 | `docs/review/AGENT_DESIGN.md` s3 | none: the agent is not built | **design only** |
| M12 | **Hybrid retrieval with a listwise reranker**: keyword plus vector (RRF) for recall, the model reorders at most the top candidates in one call; falls back to retrieval order on any failure | W2, W3 | `src/rca/rag/search.py`, `src/rca/rag/rerank.py`, `src/rca/rag/ablation.py` | `tests/unit/test_rag_search.py`, `tests/unit/test_rag_v2.py` (fake model: one call, labels not ids, order changes) | built; live measurement pending |
| M13 | **Untrusted-text wrapping and quarantine** so planted text is data, not instruction | W7 | `src/rca/safety/untrusted.py` | `tests/unit/test_safety.py` (planted instructions flagged and removed; wrapper cannot be closed or forged) | built; live paired runs pending |
| M14 | **Stateless nodes with a code-written brief**: each model call sees incident facts, a hypothesis table, digests and the remaining budget, never a growing chat | W2, W6 | `docs/review/AGENT_DESIGN.md` s3 and s5 | none yet | **design only** |
| M15 | **Thinking off, temperature 0, a fixed seed** | W2, W8 | `src/rca/llm/client.py` | accepted by the endpoint (`ENDPOINT_CHECK.md`); determinism **not yet measured** | built |
| M16 | **Windows chosen by code**: statistics start at the trigger bucket so the model is not handed a diluted signal | W3 | `src/rca/agent/rule_baseline.py` | `tests/integration/test_rule_baseline_scripted.py`; CL-02 cart-per-click fell 4% in the old window against 29% (`streams/s2.md`) | built |

## 3. Measured effect of each mechanism

Each row of the block below is computed by `tools/render_docs.py` from run artifacts. Where the artifact does not exist yet the cell says exactly which
file and which command produce it. An "effect" here is a **comparison the artifacts allow**, not a causal ablation unless the row says so.

<!-- AUTO:small_model_effects -->
| # | mechanism | what is measured | measured effect |
|---|---|---|---|
| M1 | code fills numbers | claims valid before / after code fills the placeholders | pending: `reports/eval/citation_validity.json` is missing. Produce it with: the harness step that writes this metrics file (docs/review/streams/d3.md, 'Artifacts the harness must write') |
| M2 | verdict engine | pass rate of Rule-based baseline (0 model calls) and of Single-prompt baseline | pending: `eval/runs (Rule-based baseline and Single-prompt baseline)` is missing. Produce it with: uv run rca eval-run --split dev --system rules   (then prompt, agent-no-rag, agent when they exist) |
| M3 | attribution | share error on compound incidents (rule-based baseline) | pending: `eval/runs (rule-based baseline)` is missing. Produce it with: uv run rca eval-run --split dev --system rules   (then prompt, agent-no-rag, agent when they exist) |
| M4 | digest reducer | ladder: C0 (raw output) against C1 (digests) | pending: `reports/eval/context_ladder.json` is missing. Produce it with: the context-ablation runs on dev (task T25) |
| M5 | exact tokens and guard | calls the guard had to change | pending: `investigator.db` is missing. Produce it with: an investigation or eval run that uses the gateway (the table is written by rca.llm.gateway.CallLog) |
| M6 | guided JSON and repair | model calls with invalid output; class F4 failures | pending: `investigator.db and reports/eval/failures.jsonl` is missing. Produce it with: an investigation or eval run that uses the gateway (the table is written by rca.llm.gateway.CallLog) |
| M7 | citation validator | unsupported-claim failures (class F5) | pending: `reports/eval/failures.jsonl` is missing. Produce it with: the harness failure log (tools/render_failure_log.py reads it) |
| M8 | response cache | calls served from the cache | pending: `investigator.db` is missing. Produce it with: an investigation or eval run that uses the gateway (the table is written by rca.llm.gateway.CallLog) |
| M9 | step and tool caps | completion within budget (Full agent); class F6 failures | pending: `eval/runs (Full agent)` is missing. Produce it with: uv run rca eval-run --split dev --system rules   (then prompt, agent-no-rag, agent when they exist) |
| M10 | abstention | abstention precision (Full agent) | pending: `eval/runs (Full agent)` is missing. Produce it with: uv run rca eval-run --split dev --system rules   (then prompt, agent-no-rag, agent when they exist) |
| M11 | critic | ladder: C4 (no critic) against C5 (critic) | pending: `reports/eval/context_ladder.json` is missing. Produce it with: the context-ablation runs on dev (task T25) |
| M12 | hybrid retrieval and reranker | retrieval MRR without and with the reranker | pending: `eval/retrieval_ablation.json` is missing. Produce it with: uv run python -m rca.rag.ablation --queries <retrieval queries> --out data/eval/retrieval_ablation.json |
| M13 | untrusted-text quarantine | paired injection runs where the verdict moved toward the plant | pending: `reports/eval/injection.json` is missing. Produce it with: the harness step that writes this metrics file (docs/review/streams/d3.md, 'Artifacts the harness must write') |
| M14 | stateless nodes and brief | ladder: C1 against C2 (adds the brief) | pending: `reports/eval/context_ladder.json` is missing. Produce it with: the context-ablation runs on dev (task T25) |
| M15 | thinking off, temperature 0, seed | repeat runs with identical output | pending: `reports/eval/determinism.json` is missing. Produce it with: the harness step that writes this metrics file (docs/review/streams/d3.md, 'Artifacts the harness must write') |
| M16 | windows chosen by code | no ablation is planned | see `docs/review/streams/s2.md` for the scripted-incident evidence |
<!-- AUTO:end -->

### Context ablation ladder (what the digest, brief, zoom and critic each add)

<!-- AUTO:context_ladder -->
pending: `data/reports/eval/context_ladder.json` is missing. Produce it with: the context-ablation runs on dev (task T25)
<!-- AUTO:end -->

## 4. How the small model breaks (failure log)

From `data/reports/eval/failures.jsonl` through `tools/render_failure_log.py` (classes F1-F6 and F2c, `docs/MODEL_CARD.md`). The code pre-labels each failure; a
human confirms it.

<!-- AUTO:failure_log -->
pending: `data/reports/eval/failures.jsonl` is missing. Produce it with: the harness failure log (tools/render_failure_log.py reads it)
<!-- AUTO:end -->

## 5. Prompting strategies compared

The template asks for a single-prompt baseline and at least three strategies. The proposed three (`docs/report/OUTLINE.md` R4): structured JSON with
few-shot examples, chain-of-thought or self-consistency, and decomposition (the agent's node split). Table from `data/reports/eval/prompting.json`
through `tools/render_prompting_table.py`.

<!-- AUTO:prompting_table -->
pending: `data/reports/eval/prompting.json` is missing. Produce it with: the prompting-strategy runs on dev (task T24)
<!-- AUTO:end -->

## 6. What the mechanisms do not fix

* A mechanism that makes the model's output **checkable** (M1, M7, M2) does not make it **right**: a wrong but well-cited explanation passes the validator. The judge
  items J1-J5 and human review look at that (pending).
* The digest (M4) can drop a number the model needs; failure class F2c counts it. The 80-token budget is validated on tool output, not on model use.
* Guided JSON (M6) is `json_object`, not a schema; a valid but wrong-shaped object is caught by validation, not by the decoder.
* The critic (M11) costs a call from a 10-call budget; whether it earns it is what the ladder row C5 against C4 tests.
* The cache (M8) saves time and quota; it does not improve accuracy.
