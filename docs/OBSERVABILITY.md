# Observability: Langfuse tracing

Status: **code and offline tests verified by running on 22 Nov 2026** (`tests/unit/test_obs.py`, part of the unit suite that passed: it uses a
fake client and the real Langfuse SDK with an in-memory exporter). **The live dashboard was not reached from this sandbox**, so
`tools/smoke_langfuse.py` was not run here. The team's own first live trace is recorded in `docs/deviations.md` (23 Nov, US cloud region; three
spans, server token counts, no secret key or prompt text); this page cites it and does not repeat it as its own result. The dashboard screenshots are in section 7 (26 Nov). All data is synthetic.

## 1. What Langfuse is used for

Langfuse (https://langfuse.com) is the tracing tool the programme template asks for. For each investigation it shows, in a web dashboard,
every model call and every tool call with timings, token counts and outcomes, so a reviewer can see *how* an answer was reached and where
time and tokens went. It is optional: **with no Langfuse variables set, tracing is a clean no-op** and nothing is imported or sent.

## 2. Set up

1. Create a free account and a project at https://cloud.langfuse.com (EU region) or https://us.cloud.langfuse.com (US region). The region
   must match the project: a key pair works only on the region that issued it.
2. In the project's settings create an API key pair: a **public** key (`pk-lf-...`) and a **secret** key (`sk-lf-...`).
3. Put the three values in `.env` (git-ignored; never in a commit, chat or screenshot):

```text
LANGFUSE_BASE_URL=https://us.cloud.langfuse.com
LANGFUSE_PUBLIC_KEY=<your public key>
LANGFUSE_SECRET_KEY=<your secret key>
```

`LANGFUSE_BASE_URL` is the name the dashboard shows today; the older `LANGFUSE_HOST` still works, and if both are set `LANGFUSE_BASE_URL` wins.
**All three must be set**, otherwise tracing stays off silently (that is the safe default, and it is what happened before the
`LANGFUSE_BASE_URL` fix: `docs/deviations.md`). Check names and shapes without printing values:

```bash
uv run python tools/check_env.py --require tracing
```

4. The programs do not read `.env` themselves. Start them with it loaded: `uv run --env-file .env rca start` (`docs/CONFIGURATION.md`).
   In Docker, `.env` is passed by `env_file` (`docs/DEPLOYMENT.md`).

## 3. Check it works: `tools/smoke_langfuse.py`

```bash
uv run python tools/smoke_langfuse.py
```

It reads `./.env` (or `--env FILE`; `--wait SECONDS`, default 45), authenticates, runs **one** investigation named `INV-SMOKE-<id>` with one
tool span and, if the chat endpoint is configured, one real Qwen3-8B call through the gateway, ends and flushes the trace, reads the spans back
from Langfuse and prints the trace link. It never prints a key. Exit code 0 only when the expected spans are found on the server.

| Output line | Meaning | Fix |
|---|---|---|
| `not configured, missing: LANGFUSE_BASE_URL ...` (exit 2, `NOT CONFIGURED`) | a variable is missing | set the three variables; the script lists the two regions |
| `could not reach Langfuse: <ErrorType>` | network, proxy or TLS problem | check the network; never turn TLS verification off |
| `Langfuse rejected the keys at <host>: wrong region ...` | the key pair belongs to the other region | use the host of the project that issued the keys |
| `chat endpoint not configured (...): no LLM span` | chat variables are empty | fine for a tracing-only check; the trace then has no `llm:` span |
| `after 45 s the server holds [...]; missing [...]` | ingestion lag, or a span was lost | rerun with `--wait 120`; open the printed link |
| `RESULT: PASS` | the trace is on the dashboard | open the link |

## 4. What is traced

One **trace per investigation**. Its root span is named `investigation`; everything that happens while the investigation is open hangs under it.
Hooks (each is a no-op when tracing is off): the model gateway (`src/rca/llm/gateway.py`, including cache hits), the tool wrapper
(`call_tool` in `src/rca/tools/base.py`; it needs `with get_tracer().investigation(id):` around tool calls because tools carry no id), and the
investigation store's events (`src/rca/agent/store.py`). The trace is ended by a terminal store event (`incomplete`, `investigation_completed`,
`investigation_finished`, `report_ready`, `failed`), by `end_investigation`, or by `close()`.

### How to read a trace

| Span name | Type | Created for | Attributes you will see |
|---|---|---|---|
| `investigation` | span (root) | one investigation | metadata `investigation_id`; output `{outcome}` when ended |
| `llm:<purpose>` (for example `llm:extra_checks`) | generation | each model attempt (a retry is a new span with a higher `attempt`) | model; `max_tokens` and `temperature` 0; **usage** `input`, `output`, `total` tokens as the server counted them; metadata `purpose`, `attempt`, `estimated_prompt_tokens`, `prompt_sha256`, `guard_ladder` (the pre-flight steps taken: trim, shrink, reject), `cache_hit`, `outcome`, `finish_reason`, `queue_ms`, `wire_ms`, `reply_chars`; level `ERROR` when the call failed |
| `tool:<name>` | tool | each evidence tool call | input: controlled arguments by value, free text only as length and hash; metadata `status`, `n_numbers`, `n_sessions`, `provisional`, `window`, `as_of`, a short scrubbed `reason`; level `WARNING` when the status is not `ok` |
| `event:<kind>` | event | each stored investigation event | metadata: ids, statuses and counts as they are; free-text fields (`reason`, `message`, `text`, `note`, `quote`, `query`, `error`, `detail`) only as length and hash |

Reading tips: `queue_ms` is time spent waiting for the one-request-at-a-time gate (the upGrad key allows one active request), `wire_ms` is the
network and model time; a span with `cache_hit` true was answered from the response cache and must not be used for a latency number. The
Langfuse SDK adds the project's public key to span scope metadata (`scope.attributes.public_key`); it is an identifier, not the secret key.

## 5. What is never attached

By default a trace carries **sizes, counts, hashes, statuses and the names of controlled arguments only**. `src/rca/obs/sanitize.py` and the tests
(`test_no_key_and_no_personal_data_in_any_attribute`, which dumps every attribute and searches for keys, e-mails, phone and card numbers and prompt
text) enforce this:

- never an API key or secret: configured secrets are removed by value, and key-shaped strings (`sk-...`, `pk-...`, bearer tokens, 32+ character
  tokens) are replaced by `[secret]`;
- never an e-mail address, a phone-like or card-like number (replaced by `[email]`, `[number]`);
- never prompt or reply text, search queries or ticket text (only length and a short SHA-256 hash), unless `RCA_TRACE_CONTENT=1`;
- TLS verification is the SDK's default and is not changed.

The scrubbing is a net, not a proof: it cannot recognise a person's name written in free text. That is why content capture is off by default.

## 6. `RCA_TRACE_CONTENT`

Set `RCA_TRACE_CONTENT=1` (exactly `1`; `true` does **not** count) to also attach the prompt (first 2,000 characters) and the reply (first 2,000), and a
tool's one-line summary (300), **after scrubbing**. Use it for a demo or a debugging session on synthetic data only, never with real customer text.
`check_env.py` warns when the value is anything other than `1` or empty. The smoke test prints `content capture=on` or `off (metadata only)`.

## 7. Dashboard screenshots

Taken on 26 Nov 2026 (Langfuse time) from the project's US-cloud dashboard, from real runs on the synthetic dev incidents:
`tools/langfuse_demo_traces.sh` (the agent and the agent without retrieval on the first three dev incidents each, run twice). Model replies
were served from the response cache where the request was identical, so the `llm:` spans show `cache_hit` true and `wire_ms` 0: **read tokens,
model, settings and span order from these pictures, not latency** (tool spans are not cached, so their timings are real). The keys are not
visible; the SDK's `scope.attributes.public_key` row was cropped out.

| Slot | Picture | What it shows |
|---|---|---|
| S1 | `docs/assets/screenshots/langfuse-trace-list.png` | the trace list with the root filter on: one row named `investigation` per investigation (12 in the project at that moment) |
| S2 | `docs/assets/screenshots/langfuse-span-tree.png` | one agent investigation: `investigation` (5.5 s with the cache, 8k tokens, output `{outcome}`) with its `tool:` spans in order, `tool:search_docs` and three `llm:extra_checks` calls with their token counts |
| S3 | `docs/assets/screenshots/langfuse-llm-span.png` | an `llm:explain` span (the reporter): model `Qwen/Qwen3-8B`, `max_tokens` 700, temperature 0, `finish_reason` stop, estimated prompt tokens and the server-counted usage |
| S4 | not captured | a failed or guard-trimmed call: no such call occurred in these runs |
| S5 | not captured | the 23 Nov smoke-test trace is recorded in `docs/deviations.md` and is not reproduced here |

A tool span at level `WARNING` (for example `tool:search_evidence_text` with "no text evidence found") is the tracer marking a tool status that is not
plain `ok`; it is not an error.

## 8. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| No trace appears and no error | one of the three variables is missing or empty, or `.env` was not loaded | `check_env.py --require tracing`; `uv run --env-file .env ...` |
| The log says "tracing disabled: the Langfuse client could not be created" | the SDK failed to start (a broken install, a bad setting) | `uv sync --group ui`; run the smoke test |
| Traces appear with no `llm:` spans | no model call happened (no chat key), or the call was outside an investigation | expected without keys; tool spans also need `with get_tracer().investigation(id):` |
| `rejected the keys ... wrong region` | the key pair is from the other region | set `LANGFUSE_BASE_URL` to the issuing region |
| Spans arrive late | the SDK batches and sends in the background | wait, or `--wait 120` on the smoke test |
| You see `scope.attributes.public_key` in span metadata | added by the SDK itself | harmless identifier |
