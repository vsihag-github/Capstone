# Cost analysis

Status: **pending results.** The endpoint publishes **no price**, so this page reports cost as **tokens, calls and exclusive key-hours** per run and per
investigation, all rendered from artifacts by `uv run python tools/render_docs.py`. A dollar figure appears only in section 3, from a table of **placeholder
prices that are not real** and that you can change. Nothing here is a measured money cost.

## 1. Cost per run and per investigation

An **exclusive key-hour** is one hour in which the shared chat key serves our requests and nobody else's: it is the sum of the wire time of the calls that reached
the endpoint. Cache hits cost none. Wall hours include tool time and queueing.

<!-- AUTO:cost_per_run -->
pending: `data/eval/runs/*/*/scored.jsonl` is missing. Produce it with: uv run rca eval-run --split dev --system rules   (then prompt, agent-no-rag, agent when they exist)

pending: `data/investigator.db (table llm_calls)` is missing. Produce it with: an investigation or eval run that uses the gateway (the table is written by rca.llm.gateway.CallLog)
<!-- AUTO:end -->

The plan (EVAL_PLAN s4) budgets about 6.8 hours of exclusive key time for 6,196 model calls over the week (dev about 4.9 h, held-out about 1.9 h). That is an
**estimate from assumed calls per incident**, to be replaced by the measured values above.

## 2. Other costs

| Item | Cost | Note |
|---|---|---|
| Embeddings | requests only, about 150 planned (EVAL_PLAN 2.2); no price | the same vectors can be computed locally at no per-request cost |
| Simulator and tests | CPU time on a laptop: about 12 minutes to rebuild all gold truth, about 4 minutes for the unit suite | `docs/review/streams/s1.md`, `s4.md` |
| Infrastructure for the demo | a laptop, or three containers (shop, investigator, UI) from one image on loopback ports; no cloud service | `docker-compose.yml`; **not yet run** |
| Langfuse | the hosted free cloud tier was used for the smoke trace; no price recorded | `docs/OBSERVABILITY.md` |
| People | not counted | |

## 3. Notional money cost (placeholder prices)

The table of assumptions is read from `docs/report/cost_assumptions.json`. **To use a real price, edit that file and run the renderer again.**

<!-- AUTO:notional_cost -->
**PLACEHOLDER PRICES, NOT REAL: the upGrad endpoint publishes no price. These two numbers only make the arithmetic visible; replace them with a price you can cite, and every notional figure rescales linearly.**

| assumption (edit `docs/report/cost_assumptions.json`) | value |
|---|---|
| price per million input tokens | 1.00 USD |
| price per million output tokens | 1.00 USD |

pending: `data/eval/runs/*/*/scored.jsonl` is missing. Produce it with: uv run rca eval-run --split dev --system rules   (then prompt, agent-no-rag, agent when they exist)
<!-- AUTO:end -->

## 4. What a production deployment would have to think about

None of this is measured here; it is a checklist for the reader.

| Question | Why it matters |
|---|---|
| Hosted model price or self-hosting? | the hosted endpoint here is shared and unpriced; self-hosting an 8B model needs a GPU and an operator |
| Calls per investigation | the cap is 10; a production system should record the real mean and the p90 and price those |
| Investigations per day | alerts, not users, drive volume; a noisy detector multiplies cost |
| Concurrency | one active request per key here; production needs a key pool or a larger plan |
| Cache and replay | a repeated question about the same incident should cost nothing |
| Embeddings | re-indexing the corpus when documents change |
| Observability | trace storage grows with content capture, which is off by default |
| Human time | approval and review are a real cost and the main safety control |
| Quality cost | a wrong confident answer costs more than a call; the abstention rate matters |
