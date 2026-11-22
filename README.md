# rca-shop-investigator

A synthetic e-commerce shop (the **world**) and an autonomous root-cause **investigator** that watches it, finds drops
in search-to-order conversion, and explains them with cited evidence. Everything here is built to the plan in
`rca-capstone-plan` (the build plan is the source of truth; every departure is logged in `docs/deviations.md`).
Where the build stands, and how to pick it up again: `docs/PROGRESS.md`.

All data is synthetic. Every page says so.

## The three commands

```bash
# 1. Set up (Python 3.12 and uv; the internal package registry is already set in pyproject.toml)
uv sync
uv run rca setup-model          # fetches the embedding model once, checks its hash

# 2. Start both programs (world on 8100, investigator on 8200; Ctrl-C stops both)
uv run rca start
# macOS unattended demo: keep the host awake with the lid open
# caffeinate -dims uv run rca start

# 3. Run the tests
uv run pytest -m "not owed"     # everything that is built
uv run pytest                   # everything, including the edge-case tests still owed (they fail on purpose)
```

Closing a laptop or letting it sleep pauses the live shoppers and creates real telemetry gaps. The detector marks
those buckets unknown/suppressed; it does not invent healthy traffic. For a continuous live demo keep the host awake
(and the lid open). The telemetry writer logs a warning when it resumes after a long pause.

The model endpoint is optional for starting: without `LLM_API_KEY` and `LLM_BASE_URL` the app runs and shows a
"no AI explanation available" banner. Keys come from environment variables only; the app never asks for one.

```bash
export LLM_BASE_URL=https://HOST:PORT/v1
export LLM_API_KEY=...
export LLM_MODEL=Qwen/Qwen3-8B        # default
export LLM_CA_CERT=/path/to/ca.crt    # only if the endpoint uses a custom certificate
```

### The upGrad Track B endpoints

Two separate services, each with its own key and its own CA certificate (copy `.env.example` to `.env`, fill in the keys,
`set -a; source .env; set +a`). Chat is Qwen3-8B (groups 046-065: `https://103.42.50.41:1034/v1`, `vm04-ca.crt`). Embeddings are
`bge-small-en-v1.5` (`https://103.42.50.41:1035/v1`, `vm02-ca.crt`, at most 16 texts per request, 512 tokens per chunk). Check both
from a machine that can reach them (they use a raw IP and a non-443 port, which locked-down sandboxes block):

```bash
uv run python tools/smoke_endpoints.py                    # add --context-probe to calibrate the token estimator (~7k tokens)
RCA_EMBEDDER=remote uv run rca build-corpus --allow-incomplete   # build the corpus index with the hosted embeddings
```

`RCA_EMBEDDER` is `local` (the pinned ONNX model, offline, the default) or `remote`. Both give the same model's vectors; the index
records which one built it (`meta.embedder`). Keep certificates and keys out of git (`data/` is ignored).

The browser tests use the axe accessibility checker from `ui/node_modules`, so run `cd ui && npm install` once before
`pytest` (Node is not needed to run the apps, only to rebuild the styles and to run those tests).

## Rebuilding the styles (only if you change the UI)

Node is needed only to rebuild the CSS; the built files are committed.

```bash
cd ui && npm install && npm run build:css && npm run build:vendor
```
