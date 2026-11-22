# Model gateway (step 7)

`rca.llm.client.ModelClient` is the only HTTP transport to an OpenAI-compatible chat endpoint. `Gateway` serializes calls in one investigator process, counts every attempt against a per-investigation budget, validates JSON via a caller-provided Pydantic model, and logs only metadata to `CallLog(data/investigator.db)`. `fit_prompt` trims optional evidence before mandatory instructions. The seven supported purposes include the A1 extraction/follow-up additions. Thinking is disabled and removed from final output; the configured key is supplied through `Settings.from_env()` and never written to the call log.

Use `Gateway(Settings.from_env())` after configuring `LLM_API_KEY` and `LLM_BASE_URL` in the process environment; `LLM_MODEL` defaults to `Qwen/Qwen3-8B`, and `LLM_CA_CERT` can supply a certificate. Without a configured endpoint the gateway raises `NotConfigured`, and the investigator should show evidence without an AI explanation. No real model was contacted as part of step 7; the offline stand-in in `tests/doubles/fake_llm.py` exercises transport and reply shape.

Remaining integration work: step 8 will attach the gateway to the investigation lifecycle, budget and UI events, and own the live-process PID marker `data/llm.lock`. Step 11 must refuse concurrent evaluation while that marker names a live process. Step 13 will test the real approved model, stream chunk timing, tokenizer safety margin and model-health status pill. The step-6 corpus remains a pilot until human-authored records and review arrive.


## upGrad endpoint facts (Learner Guide, 5 Nov 2026) and how the code meets them

| Fact | Where the code deals with it |
|---|---|
| Chat model `Qwen/Qwen3-8B`; base URL already ends in `/v1`, append `/chat/completions` once | `ModelClient` appends the path to `LLM_BASE_URL` (trailing slash stripped) |
| Own CA certificate per VM (groups 046-065: `vm04-ca.crt`); keep verification on | `LLM_CA_CERT` becomes `verify=`; the smoke test fails on a wrong certificate, never disables checking |
| **1 active request per key across everyone using it**; a second one gets 429 | One FIFO gate per process; 429 is retried after 2, 4, 8 s (cap 60 s of waiting), then "model busy". Teammates sharing the key will meet 429s: evaluation runs should be scheduled, not run in parallel |
| 60 requests per minute per key | Not limited in code yet; one call takes seconds, so the single gate keeps us far below it. A token bucket is needed before any parallel evaluation |
| 8,192 tokens input + output; `max_tokens` 1..1,024 (512 if omitted) | `max_tokens` is always sent (per purpose, at most 1,024); `fit_prompt` limits prompts to 6,000 estimated tokens (chars / 3.2). `tools/smoke_endpoints.py --context-probe` checks that estimate against the real tokenizer |
| 400 means a bad body, model id, context or `max_tokens` | The gateway reports every 400 as "context length rejected". The smoke test tests `seed`, `chat_template_kwargs` and `response_format` one at a time, so a 400 caused by one of them is identified |
| Chat, streaming and tool-call replies are supported; **no embeddings on the chat endpoints** | We do not use native tool calls (decision: compact catalog, guided JSON). Embeddings use the separate service |
| Embeddings: `POST /v1/embeddings`, model `bge-small-en-v1.5`, 384 dimensions, at most 16 texts per request, 512 tokens per chunk, shared key, own certificate (`vm02-ca.crt`) | `RemoteEncoder` (`rca/rag/embed.py`): batches of 16, replies re-ordered by `index`, dimension and finiteness checked, vectors re-normalised, retries 2/4/8 s on 429/5xx/timeout, fixed safe error messages (the key never appears in one) |
| The service does not know about queries | `RemoteEncoder.embed(..., query=True)` adds the BGE retrieval prefix, exactly as the local encoder does |

Decision (22 Nov): the upGrad emails provide the hosted embeddings endpoint for RAG, so it is the default whenever its settings are
present (`RCA_EMBEDDER=auto`). The pinned local ONNX model (same model, no quota, no network) remains the fallback when the
service is not configured and is what the test suite always uses, so tests are offline and deterministic. Parity between the two
(cosine >= 0.98 on documents and queries) is checked by `tools/smoke_endpoints.py`; keep it in the report as the evidence that the
fallback is equivalent.
