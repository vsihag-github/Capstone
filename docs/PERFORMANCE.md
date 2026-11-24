# Performance

Status: **pending results.** Nothing here is measured yet: no run has used the model endpoint from this repository's harness, and the agent is not built.
The blocks below are rendered by `uv run python tools/render_docs.py` from the `llm_calls` table (`data/investigator.db`) and from the scored rows of each run
(`data/eval/runs/`). Cache hits are flagged and are **never** in a latency sample. All runs are on a synthetic shop.

## 1. What the model endpoint allows

The endpoint is shared by the whole team. Its published limits (learner guide, repeated in `docs/review/ENDPOINT_CHECK.md`; this repository has not verified
them) are one active request per key, 60 requests a minute, 8,192 tokens in plus out, and `max_tokens` up to 1,024. Because of the single slot, **the binding limit
is time, not the request rate**: at about 4 seconds a call, a serial run issues about 15 calls a minute (EVAL_PLAN s4, an estimate from 8 measured calls).

Measured earlier (22 and 23 Nov; `docs/review/ENDPOINT_CHECK.md`, EVAL_PLAN Appendix B): a minimal completion took about 0.1 s; a guided-JSON call of about 150
completion tokens took 3.2-3.7 s at 293-2,516 prompt tokens, decode about 45 tokens per second. Those were 8 calls on one day; the blocks below replace them
when real runs exist.

## 2. Latency

<!-- AUTO:latency -->
pending: `data/investigator.db (table llm_calls)` is missing. Produce it with: an investigation or eval run that uses the gateway (the table is written by rca.llm.gateway.CallLog)

pending: `data/eval/runs/*/*/scored.jsonl` is missing. Produce it with: uv run rca eval-run --split dev --system rules   (then prompt, agent-no-rag, agent when they exist)
<!-- AUTO:end -->

## 3. Tokens, LLM calls and tool calls per task

At most 10 LLM calls and 20 tool calls per investigation (`LIMITS`, `STEP_CAP`). A step is one LLM call.

<!-- AUTO:tokens_calls -->
pending: `data/eval/runs/*/*/scored.jsonl` is missing. Produce it with: uv run rca eval-run --split dev --system rules   (then prompt, agent-no-rag, agent when they exist)
<!-- AUTO:end -->

## 4. Throughput against the endpoint limits

<!-- AUTO:throughput -->
| published limit | value |
|---|---|
| active requests per key (whole team) | 1 |
| requests per minute | 60 |
| tokens, prompt plus answer | 8,192 |
| `max_tokens` | 1 to 1,024 |

pending: `data/investigator.db (table llm_calls)` is missing. Produce it with: an investigation or eval run that uses the gateway (the table is written by rca.llm.gateway.CallLog)
<!-- AUTO:end -->

## 5. Cache

A cache hit costs no call and no budget; replay mode runs with no key at all (`src/rca/llm/cache.py`).

<!-- AUTO:cache -->
pending: `data/investigator.db (table llm_calls)` is missing. Produce it with: an investigation or eval run that uses the gateway (the table is written by rca.llm.gateway.CallLog)
<!-- AUTO:end -->

## 6. What affects performance

| Factor | Effect | Source |
|---|---|---|
| Single active request per key | every extra call is team time; a second person's run waits or gets a 429 | EVAL_PLAN s4 (reservation windows are a convention, not a lock) |
| Output length | decode dominates: prompt size barely matters (+0.2-0.4 s from 293 to 2,516 tokens) | EVAL_PLAN Appendix B |
| Reporter output (about 700 tokens) | about 15 s, **extrapolated, not measured** | EVAL_PLAN s4 |
| Digest size and the pre-flight guard | keep prompt + `max_tokens` inside 8,192 | `docs/SMALL_MODEL.md` M4, M5 |
| Embeddings | 20-50 ms a request, noisy (40 texts ranged from 0.15 s to 1.06 s) | `docs/review/ENDPOINT_CHECK.md` |
| Simulator | a gold world builds in about 11 s, the shared base in about 36 s | `docs/review/streams/s1.md` |
