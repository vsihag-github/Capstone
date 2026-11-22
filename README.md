# rca-shop-investigator

A synthetic e-commerce shop (the **world**) and an autonomous root-cause **investigator** that watches it, finds drops
in search-to-order conversion, and explains them with cited evidence. Everything here is built to the plan in
`rca-capstone-plan` (the build plan is the source of truth; every departure is logged in `docs/deviations.md`).
Where the build stands, and how to pick it up again: `docs/PROGRESS.md`.

All data is synthetic. Every page says so.

## The three commands

```bash
# 1. Set up (Python 3.12 and uv; packages come from public PyPI, pinned and hash-checked by uv.lock;
#    on a company network see docs/OFFICE_NETWORK.md)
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
uv run rca build-corpus --allow-incomplete   # with the EMBEDDINGS_* settings present this uses the hosted embeddings
```

`RCA_EMBEDDER` is `auto` (the default: the hosted service when `EMBEDDINGS_BASE_URL` and `EMBEDDINGS_API_KEY` are set, otherwise
the pinned local ONNX model), `remote` or `local`. Both give the same model's vectors; the index records which one built it
(`meta.embedder`). Tests always run `local`. Keep certificates and keys out of git (`data/` is ignored).

The browser tests use the axe accessibility checker from `ui/node_modules`, so run `cd ui && npm install` once before
`pytest` (Node is not needed to run the apps, only to rebuild the styles and to run those tests).

## The Streamlit front end

Track B asks for a Streamlit (or React) front end. It is a thin client of the two programs (it never opens their databases, never
touches the sealed truth), rate limited per browser session, and says plainly when something is not built yet.

```bash
uv sync --group ui                       # Streamlit is an optional group (pip users: pip install -r requirements-ui.txt)
uv run rca start                         # the shop (8100) and the investigator (8200)
python -m rca.ui                         # the front end on http://127.0.0.1:8501 (RCA_UI_PORT, RCA_UI_ADDRESS)
```

Pages: **Monitors and incidents** (the 14 detector monitors and the incident list), **Investigation** (the evidence trace of a run;
the follow-up box stays closed until a validated report exists), **Knowledge base** (the same dated hybrid search the agent uses),
**Results** (only what was measured), **Demo controls** (inject or reset a fault in the demo shop, behind a confirmation).
`tests/unit/test_ui.py` drives every page with Streamlit's test runner; no browser or running shop is needed.

## Rebuilding the styles (only if you change the UI)

Node is needed only to rebuild the CSS; the built files are committed.

```bash
cd ui && npm install && npm run build:css && npm run build:vendor
```
