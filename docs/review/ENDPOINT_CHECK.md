# Endpoint check: first live calls to the upGrad services

Date: 22 Nov 2026. Run from a developer laptop with `uv run python tools/smoke_endpoints.py [--context-probe]`.
No keys appear in this file. Results are from one machine on one day; latencies vary run to run.

## Result

`RESULT: chat PASS, embeddings PASS` on every run (three runs: before `rca setup-model`, after it, and with `--context-probe`).
Nothing needed fixing in the gateway or the embeddings client.

## Chat: Qwen/Qwen3-8B (`https://103.42.50.41:1034/v1`)

| Check | Result |
|---|---|
| `GET /models` | HTTP 200 |
| TLS | Verified with the vm04 certificate (verification on) |
| Thinking text in reply | None (`enable_thinking=false` honoured) |
| `Gateway.chat_json` | OK, 1 attempt |
| `Gateway.chat_stream` | OK; final text delivered once (1 callback) |

Accepted optional parameters (none returned HTTP 400, so the gateway keeps sending all four):

| Parameter | Accepted |
|---|---|
| `temperature=0` | yes |
| `seed` | yes |
| `chat_template_kwargs.enable_thinking=false` | yes |
| `response_format=json_object` | yes |

Limits (from the learner guide; the smoke test prints them but does not enforce or verify them):
1 active request per key across the team, 60 requests/minute, 8,192 tokens input plus output, `max_tokens` 1 to 1,024 (default 512).

Latency of a minimal completion (30 prompt tokens, 2 completion tokens): 105 ms, 104 ms, 110 ms across the three runs.

Context probe, first version (22 Nov): the server counted 2,304 prompt tokens for a probe text that the old estimator counted as
6,006, and I wrote that the estimator was conservative. **That conclusion was wrong.** The probe text was repetitive prose, the one
kind of text the estimator overcounts. See "Token counting: calibration" below, where realistic JSON is undercounted by almost half.

## Embeddings: bge-small-en-v1.5 (`https://103.42.50.41:1035/v1`)

| Check | Run 1 (no local model) | Run 2 | Run 3 (with probe) |
|---|---|---|---|
| 2 texts, shape (2, 384) | 62 ms | 116 ms | 330 ms |
| 40 texts, 3 requests of at most 16 | 151 ms | 1,059 ms | 848 ms |
| One-text call, median | 20 ms | 48 ms | 21 ms |

Latency is noisy (the 40-text call ranged from 151 ms to 1,059 ms), so treat these as order of magnitude, not a benchmark.

Parity with the local ONNX model (`models/bge-small-en-v1.5`, downloaded and SHA-256 verified by `rca setup-model`):

| Inputs | Min cosine | Mean cosine | Required |
|---|---|---|---|
| documents | 1.0000 | 1.0000 | at least 0.98 |
| queries | 1.0000 | 1.0000 | at least 0.98 |

Limit confirmed, then handled (23 Nov): see "512-token limit" below.

## Corpus index and retrieval

`uv run rca build-corpus --allow-incomplete` wrote `data/corpus.db`, corpus version
`8382acd390756291f215446ee1a43f0912982febeb6bcaa2d471eeb68ec17e9e`. The build warned: pilot-only corpus, team-authored records and
human review still missing.

**Correction (23 Nov):** this section first said the build used hosted embeddings. It did not: `uv run rca ...` does not read `.env`, so
`RCA_EMBEDDER=auto` fell back to the local model. I re-ran both commands with `uv run --env-file .env` (the index then records
`embedder = remote`) and got the same corpus version and identical hit rates, which is what the 1.0000 parity predicts. To use the hosted
service from `rca` commands, load `.env` first: `uv run --env-file .env rca build-corpus --allow-incomplete`.

`uv run python -m rca.rag.evaluate` (seed 42, 50 scripted leave-one-out cases from the 450 synthetic scripted records; same numbers with the local and the hosted embedder):

| Mode | hit@3 | hit@5 |
|---|---|---|
| keyword | 0.58 (29/50) | 0.68 (34/50) |
| vector | 0.66 (33/50) | 0.68 (34/50) |
| hybrid | 0.56 (28/50) | 0.66 (33/50) |

Hand-written cohort: unavailable (0 of 50 required source-labelled hand-written records), so no hand-written scores exist.

### Reading these numbers

- These are **pilot, synthetic** numbers. The records come from one generator, so the scores mostly measure the generator, not real
  incident retrieval. Do not quote them as retrieval quality.
- They differ from the earlier documented run (hybrid 0.72 / 0.74, vector 0.70 / 0.72, keyword 0.68 / 0.74 at hit@3 / hit@5). That run was
  on the earlier corpus and local embeddings; the corpus has since been regenerated (450 records, audit clean), so the two are not
  like for like. I have not isolated how much of the change comes from the corpus and how much from the embedder.
- Hybrid is **not** better than either single mode here; at hit@3 it is the lowest. With 50 cases, one case is 2 points, so the
  gaps (28 vs 29 vs 33 cases) are small and could be noise; no significance test was run. The earlier note that hybrid shows no gain over keyword still holds.
- Not measured: precision, MRR, a reranker, a chunking comparison. These are gap G-13 in `PHASE1_GAP_REPORT.md`.

## 512-token limit (embeddings)

Before: a ~660-token chunk got `embeddings request failed (HTTP 422)` from `RemoteEncoder`, with no hint of the cause.

Measured with the pinned BGE tokenizer on the live service: 510, 511 and **512** tokens (the `[CLS]` and `[SEP]` markers count) return
HTTP 200; 513 returns HTTP 422 with the message "`inputs` must have less than 512 tokens". So the service accepts exactly the 512 that the
local encoder truncates to (`enable_truncation(max_length=512)`), whatever the wording says. The service's own count equalled the
tokenizer's count (for example 802 for an 802-token text).

After:
- `RemoteEncoder` counts tokens with the pinned, hash-checked BGE tokenizer (the one `rca setup-model` installs; query prefix included)
  and cuts any text over 512 at the token where the local encoder cuts. `encoder.truncated` lists the input positions it cut;
  `build_index` logs the document ids of cut chunks as a warning. If the tokenizer file is missing the guard is off.
- HTTP 422 now raises: "embeddings request refused (HTTP 422): each text must be within 512 tokens; check input texts 0 to 15"
  (the batch positions). It is not retried and never echoes the server's reply.
- Live check, a ~1,000-token text: embedded without error, cut at position 0, cosine with the local encoder **1.0000** for documents and
  for queries. The smoke test now reports this instead of a warning.
- Tests: `tests/unit/test_remote_embed.py` (28 tests; 9 new), including one that uses the real tokenizer and proves the cut equals the
  local encoder's 512 tokens (it skips if `rca setup-model` has not been run).

The corpus itself is not affected: of the 537 chunks in the current index the longest is 171 BGE tokens, none is over 512. The guard
matters for longer documents added later; `build_index` will name any chunk it has to cut.

## Token counting: calibration (chat)

Method: six prompts sent with `max_tokens=1` and `enable_thinking=false`, system plus user message. The server's `prompt_tokens` is the
reference. "Estimate" is the old `estimate_tokens` (3.2 characters per token). "Exact" is the Qwen3-8B tokenizer's count of the system
and user text plus a fixed 17 tokens of chat-template overhead (measured as the server's count minus the tokenizer's for `"x"`, `"y"`).

| Prompt (what it is) | Characters | Server | Old estimate | Estimate / server | Exact | Exact / server |
|---|---|---|---|---|---|---|
| JSON tool-result digest, 3 results | 2,825 | 1,635 | 883 | **0.54** | 1,635 | 1.0000 |
| JSON tool-result digest, 12 results | 10,724 | 6,373 | 3,352 | **0.53** | 6,373 | 1.0000 |
| Corpus chunk, 1 | 382 | 87 | 120 | 1.38 | 87 | 1.0000 |
| Corpus chunks, 8 | 2,589 | 565 | 810 | 1.43 | 565 | 1.0000 |
| Mixed prompt (question, digest, past incidents), small | 3,505 | 1,770 | 1,096 | **0.62** | 1,770 | 1.0000 |
| Mixed prompt, large | 10,932 | 5,739 | 3,417 | **0.60** | 5,739 | 1.0000 |

What this says:
- The old estimator **undercounts by about 40 to 47% on anything with numbers or JSON** and overcounts prose by about 40%. The numbers in
  a digest cost about one token per digit and symbol. A prompt that `fit_prompt` fitted to 6,000 estimated tokens could be about
  10,000 real tokens, over the 8,192 window (input plus output). This was not visible before because nothing enforced the window and
  the first probe used repetitive prose.
- The exact count matched the server on all six prompts (ratio 1.0000), and again on the smoke test's own probe (1,163 against 1,163;
  the old estimate said 660, ratio 0.57).
- Caveats: the digests are **constructed** from the repo's `Evidence` model with random numbers (seeded), not output of the running
  tools; the corpus chunks are real, from `data/corpus.db`. Six prompts, one model, one day. If real tool output differs in
  structure, the ratio will differ, but the exact count does not depend on that.

Changes:
- `rca setup-model` also fetches the Qwen3-8B `tokenizer.json` (Apache-2.0, revision `b968826d9c46`, SHA-256 pinned and verified,
  `models/qwen3-8b/`). New `src/rca/llm/tokens.py`: `count_tokens`, `request_tokens` (adds the 17-token overhead), and a fallback
  over-count used only if the file is missing.
- `fit_prompt` (`rca/llm/prompt.py`) and the gateway's logged prompt size now use these counts. The default limit stays 6,000.
- The fallback was checked to be at or above the real count on the six prompts above and on adversarial strings (all digits, symbols,
  CJK, emoji, hex ids, one long letter run, log lines); it is 1.0 to 2.1x on JSON/prose/mixed text. The checks are in
  `tests/unit/test_llm_tokens.py`. It is a heuristic, not a proof.
- Not changed: `rag.index.estimate_tokens` still sizes retrieval packing and the indexed token column (prose, where it overcounts).
- Not done: nothing yet **enforces** the 8,192-token window. `fit_prompt` is not called by any agent node (there are none), and the
  gateway does not refuse an oversize request. With exact counts the budget could be raised from 6,000 toward about 7,100
  (8,192 minus `max_tokens` 1,024 minus a margin); I left it at 6,000 because that is a decision for the agent design.
