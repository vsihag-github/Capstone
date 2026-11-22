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

Context probe: the real server counted 2,304 prompt tokens for a probe text that our estimator counts as 6,006 (ratio 0.38).
The estimator is conservative (overcounts), so the 6,000-token prompt limit in `rca/llm/prompt.py` stays as it is.
This is one probe text, not a sweep, so the ratio is specific to that text.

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

Limit confirmed: a chunk of about 660 tokens was refused with HTTP 422, so chunks must stay under 512 tokens. The smoke test reports
this as a warning, not a failure. It confirms the documented 512-token limit; the indexer's chunking must respect it.

## Corpus index and retrieval

`uv run rca build-corpus --allow-incomplete` wrote `data/corpus.db`, corpus version
`8382acd390756291f215446ee1a43f0912982febeb6bcaa2d471eeb68ec17e9e`. The build warned: pilot-only corpus, team-authored records and
human review still missing. The build used hosted embeddings (`RCA_EMBEDDER=auto` with the `EMBEDDINGS_*` settings present).

`uv run python -m rca.rag.evaluate` (seed 42, 50 scripted leave-one-out cases drawn from the 450 synthetic scripted records):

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
