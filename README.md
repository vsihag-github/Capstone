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

The browser tests use the axe accessibility checker from `ui/node_modules`, so run `cd ui && npm install` once before
`pytest` (Node is not needed to run the apps, only to rebuild the styles and to run those tests).

## Rebuilding the styles (only if you change the UI)

Node is needed only to rebuild the CSS; the built files are committed.

```bash
cd ui && npm install && npm run build:css && npm run build:vendor
```
