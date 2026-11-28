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
