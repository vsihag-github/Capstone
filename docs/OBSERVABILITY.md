# Observability: Langfuse traces

Ported on 28 Nov 2026 from `deepak-m1shra/agentic-ai-capstone` (`feature/upgrad-endpoints` at `4ce7355`, `src/rca/obs/`), where
the tracer was verified against a live Langfuse project. Here it is tested offline only (`tests/unit/test_obs.py`).

## What is traced

One trace per investigation, root span `investigation`, with children:

| Span | Where the hook is | Carries |
|---|---|---|
| `llm:<purpose>` (generation), one per model attempt, retries included | `src/rca/llm/gateway.py` (`Gateway._attempt`) | model, `max_tokens`, estimated prompt tokens, usage (input, output, total), outcome, queue and wire time, prompt hash |
| `tool:<name>` (tool) | `src/rca/tools/base.py` (`call_tool`) | controlled arguments by value, free text by length and hash, status, counts |
| `event:<kind>` | `src/rca/agent/store.py` (`_event`) | ids, statuses, counts; free text by length and hash |

The root opens with the first stored event of the investigation, tool calls attach to it inside `collect_pending`
(`src/rca/agent/queue.py`), and it ends at the terminal events `report_ready`, `incomplete` or `review_requested`.
An investigation waiting for its re-test keeps its root open in the same process.

## Rules

- Off unless all three of `LANGFUSE_BASE_URL`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` are set (`.env.example`).
- Never raises into an investigation; a broken or unreachable Langfuse means no trace, not a failed investigation.
- No keys and no prompt or reply text by default. `RCA_TRACE_CONTENT=1` attaches scrubbed text (`src/rca/obs/sanitize.py`).
- TLS verification is the SDK default and is not changed.
- The SDK is not in `uv.lock` (see `docs/deviations.md`, 28 Nov); scripts add it with `uv run --with 'langfuse==5.2.0'`.

## Producing the dashboard traces (on the Mac, needs the endpoint)

```bash
bash tools/langfuse_demo_traces.sh 3     # about 2-4 minutes, 1-3 model calls per run, one request at a time
```

Each run builds an isolated synthetic history, the real detector raises the alarm, then the real checklist (10 tool calls)
and the real Qwen3-8B ranking run. In Langfuse, Tracing, filter `name = investigation`: three traces, each with 10 `tool:`
spans, one or more `llm:rank_causes` generations with token counts, and an `event:` span for every stored step, ending with
`event:review_requested` or `event:report_ready`. All runs use the id `INV-1` (each has its own disposable data folder).
For the live app, `uv run --env-file .env --with 'langfuse==5.2.0' rca start` traces every investigation it runs.

## Public example traces (29 Nov 2026)

Five traces from the one held-out run of the investigator on `eval_b` (60 incidents, 29 Nov), each shared publicly from its Share menu
in Langfuse and checked in a private window. They were chosen to show a mix of outcomes, not the best ones. Each has the `investigation`
root, ten `tool:` spans, the `llm:rank_causes` generation with token counts, and the `event:` spans of the stored steps. Prompt and reply
text is off by default (`RCA_TRACE_CONTENT=0`), so these show ids, counts, timings and token usage, not prompt text.

| # | What the incident was | Public trace |
|---|---|---|
| 1 | passed (a cause list that was right) | https://us.cloud.langfuse.com/project/cmwsajm6x09ypad0evz2p8836/traces/ddf8140a5985deaaee821166fcf4b95f |
| 2 | passed (a cause list that was right) | https://us.cloud.langfuse.com/project/cmwsajm6x09ypad0evz2p8836/traces/1ccaf2aba07a9ec7bcb30b14d0aa6c75 |
| 3 | failed: a wrong cause | https://us.cloud.langfuse.com/project/cmwsajm6x09ypad0evz2p8836/traces/8a6b5160f26ea235dc3dcd7a8f0dc0ef |
| 4 | failed: a wrong cause | https://us.cloud.langfuse.com/project/cmwsajm6x09ypad0evz2p8836/traces/d5e7f4840dba13bd4598c667b85a2e41 |
| 5 | failed: named a cause when "inconclusive" was right | https://us.cloud.langfuse.com/project/cmwsajm6x09ypad0evz2p8836/traces/ae531a80ea49a5854b6c0e56d6d5fd36 |

A trace recorded with prompt and reply text on (`RCA_TRACE_CONTENT=1`, a demo run on the practice set) is the one linked from the
submission's short link: https://us.cloud.langfuse.com/project/cmwsajm6x09ypad0evz2p8836/traces/5a4d616d812bce6dd76afcaf7a5f47cc?observation=6f7056d33035a08f
