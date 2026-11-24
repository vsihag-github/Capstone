# Configuration: every environment variable

Status: **verified by running on 22 Nov 2026 (Linux, Python 3.12.3)** for the table (a unit test compares it with the code) and for
`tools/check_env.py` (its output below was captured from real runs). Nothing here was tested against the live upGrad or Langfuse
services: the sandbox this page was written in cannot reach them. All data in the project is synthetic.

## 1. How settings are read

All settings are environment variables. The programs never ask for a key and never read `.env` themselves. Which tool loads `.env`:

| You run | Does it read `.env`? | What to do |
|---|---|---|
| `uv run rca ...` (`start`, `build-corpus`, `backfill`, ...) | **No** | `uv run --env-file .env rca ...`, or `set -a; source .env; set +a` first (macOS / Linux) |
| `uv run python -m rca.ui` | **No** | same as above |
| `uv run python tools/smoke_endpoints.py`, `tools/smoke_langfuse.py` | Yes (`./.env`, or `--env FILE`) | nothing |
| `uv run python tools/check_env.py` | Yes (`./.env`, or `--env FILE`) | nothing |
| `docker compose up` | Yes (`env_file: .env`, optional) | see `docs/DEPLOYMENT.md` |

This is the most common surprise: `RCA_EMBEDDER=auto` quietly falls back to the local encoder when `.env` was not loaded, so the
index is built with the wrong encoder and nothing fails. The index records which encoder built it (`meta.embedder`).

Rules the code applies to every value (`src/rca/core/config.py`): surrounding spaces are removed; an empty value counts as not set; a
trailing `/` on a base URL is removed; a port that is not a whole number from 0 to 65535, an unknown `RCA_EMBEDDER` or an unknown
`RCA_DISPLAY_TZ` stops the command with a `ConfigError` that names the variable (today it appears as a Python traceback whose last line is that message). A missing chat key or URL does **not** stop anything: the
investigator runs and shows "No AI explanation available".

Keys live only in `.env` (git-ignored) or in the process environment. Certificates live in `data/certs/` (git-ignored). Never put either
in a commit, a chat, a log or a screenshot. TLS verification is always on.

## 2. The variables

Generated from `tools/check_env.py` (`uv run python tools/check_env.py --table`); `tests/unit/test_check_env.py` fails if this page, that
list and the variables found in `src/`, `tools/`, `docker/` and `.env.example` ever differ. "Required when: never" means the project works
without it. Examples are placeholders, never real values. "Secret: yes" means it must not be logged or committed (the code redacts these
by name and by value: `src/rca/safety/secrets.py`, `src/rca/obs/sanitize.py`).

### Chat model (the upGrad Qwen3-8B service)

| Name | Purpose | Default | Required when | Secret | Example |
|---|---|---|---|---|---|
| `LLM_BASE_URL` | Base URL of the chat endpoint; it already ends in `/v1`, the code appends `/chat/completions`. | (empty) | you want AI explanations (with `LLM_API_KEY`) | no | `https://HOST:PORT/v1` |
| `LLM_API_KEY` | Key for the chat endpoint. Sent as a bearer token, never logged or traced. | (empty) | you want AI explanations (with `LLM_BASE_URL`) | yes | `replace-with-your-key` |
| `LLM_MODEL` | Model id sent to the chat endpoint. | `Qwen/Qwen3-8B` | never (optional) | no | `Qwen/Qwen3-8B` |
| `LLM_CA_CERT` | PEM file that verifies the chat endpoint's certificate (the upGrad VM has its own CA). TLS verification stays on. | (empty: the system certificates) | the endpoint uses a private CA | no | `./data/certs/vm04-ca.crt` |

### Embeddings (the upGrad bge-small service) and the encoder choice

| Name | Purpose | Default | Required when | Secret | Example |
|---|---|---|---|---|---|
| `EMBEDDINGS_BASE_URL` | Base URL of the hosted embeddings endpoint (ends in `/v1`). | (empty) | `RCA_EMBEDDER=remote`, or `auto` and you want the hosted encoder (with the key) | no | `https://HOST:PORT/v1` |
| `EMBEDDINGS_API_KEY` | Key for the embeddings endpoint (a different key from the chat key). | (empty) | `RCA_EMBEDDER=remote`, or `auto` and you want the hosted encoder (with the URL) | yes | `replace-with-your-key` |
| `EMBEDDINGS_MODEL` | Model id sent to the embeddings endpoint. | `bge-small-en-v1.5` | never (optional) | no | `bge-small-en-v1.5` |
| `EMBEDDINGS_CA_CERT` | PEM file for the embeddings endpoint. It is a different file from the chat one (vm02, not vm04). | (empty: the system certificates) | the endpoint uses a private CA | no | `./data/certs/vm02-ca.crt` |
| `RCA_EMBEDDER` | Which encoder builds and queries the corpus index: `auto` = hosted when its URL and key are set, else the local ONNX model; `remote` = hosted only; `local` = offline only. Tests always use `local`. | `auto` | never (optional) | no | `local` |

### Langfuse tracing

| Name | Purpose | Default | Required when | Secret | Example |
|---|---|---|---|---|---|
| `LANGFUSE_BASE_URL` | Langfuse server URL (the region your project lives in). Wins over `LANGFUSE_HOST`. | (empty) | you want traces (with both keys) | no | `https://cloud.langfuse.com` |
| `LANGFUSE_HOST` | The older name of `LANGFUSE_BASE_URL`; used only if `LANGFUSE_BASE_URL` is not set. | (empty) | never (use `LANGFUSE_BASE_URL`) | no | `https://us.cloud.langfuse.com` |
| `LANGFUSE_PUBLIC_KEY` | Langfuse project public key (`pk-lf-...`). Treated as a secret here. | (empty) | you want traces | yes | `replace-with-your-public-key` |
| `LANGFUSE_SECRET_KEY` | Langfuse project secret key (`sk-lf-...`). | (empty) | you want traces | yes | `replace-with-your-secret-key` |
| `RCA_TRACE_CONTENT` | `1` attaches prompt and reply text to traces (scrubbed). Only the exact value `1` turns it on. | (off: sizes, counts and hashes only) | never (optional) | no | `1` |

### The shop, the investigator and the data folder

| Name | Purpose | Default | Required when | Secret | Example |
|---|---|---|---|---|---|
| `RCA_DATA_DIR` | Folder for the databases (catalog, telemetry, corpus index, investigator store) and logs. | `./data` | never (`/app/data` in Docker) | no | `./data` |
| `RCA_WORLD_PORT` | Port of the shop (the world program). | `8100` | never (optional) | no | `8100` |
| `RCA_INVESTIGATOR_PORT` | Port of the investigator program. | `8200` | never (optional) | no | `8200` |
| `RCA_DEMO_MODE` | `1`, `true` or `yes`: the presenter's operator routes (inject, reset, the markers route) answer. It does **not** stop investigations. Any other value is off. | off (on in `docker-compose.yml`) | never (optional) | no | `1` |
| `RCA_COLLECT_INVESTIGATIONS` | `0`, `false` or `no` stops the investigator from running queued investigations (they stay `queued`). Anything else runs them: Rule-based baseline checks, re-test, then a checked rule-based report with no model call. | on | never (optional) | no | `0` |
| `RCA_AGENT_CONFIG` | The agent's JSON config file (prompts, node budgets, planner rule, strategies; `tools/agent_config.py`). Unset: the defaults in `rca.agent.prompts`. A held-out agent run requires it (the frozen `dev-final-v1` file). | unset (defaults) | never (optional) | no | `data/agent/agent.json` |
| `RCA_LLM_CACHE_MODE` | The agent's response cache in the evaluation harness: `readwrite` (default), `replay` (no endpoint call; a miss fails) or `off`. | readwrite | never (optional) | no | `replay` |
| `RCA_SIMULATOR` | `0`, `false` or `no` starts the shop with no simulated shoppers. | on | never (optional) | no | `0` |
| `RCA_DISPLAY_TZ` | IANA time zone used to display times. Stored times stay UTC. | `UTC` | never (optional) | no | `Asia/Kolkata` |

### The Streamlit front end

| Name | Purpose | Default | Required when | Secret | Example |
|---|---|---|---|---|---|
| `RCA_UI_PORT` | Port of the Streamlit front end. | `8501` | never (optional) | no | `8501` |
| `RCA_UI_ADDRESS` | Address the front end listens on. Keep `127.0.0.1` unless it runs in a container. | `127.0.0.1` | never (`0.0.0.0` in Docker) | no | `127.0.0.1` |
| `RCA_INVESTIGATOR_URL` | Where the front end finds the investigator. | `http://127.0.0.1:<RCA_INVESTIGATOR_PORT>` | the program runs on another host (Docker: `http://investigator:8200`) | no | `http://127.0.0.1:8200` |
| `RCA_WORLD_URL` | Where the front end finds the shop (demo controls). | `http://127.0.0.1:<RCA_WORLD_PORT>` | the program runs on another host (Docker: `http://shop:8100`) | no | `http://127.0.0.1:8100` |

### Docker, tests and the specification folder

| Name | Purpose | Default | Required when | Secret | Example |
|---|---|---|---|---|---|
| `RCA_SPEC_DIR` | Folder holding the specification (`spec/`), for tests and experiments. | `./spec` of the repository | never (optional) | no | `./spec` |
| `INIT_BUILD_CORPUS` | Docker init step only: `1` also builds the retrieval index (`docker/init.sh`). | `0` | never (optional) | no | `1` |
| `RCA_CHROMIUM` | Path of a Chromium binary for the browser tests, when Playwright's own build is missing. | (empty: Playwright's browser or the cached one) | never (optional) | no | `/usr/bin/chromium` |

Not read by this project but used around it (set them in your shell, not in `.env`):

| Name | When | What it does |
|---|---|---|
| `UV_SYSTEM_CERTS=1` | a company network inspects HTTPS | uv trusts the operating system's certificate store (older uv: `UV_NATIVE_TLS=1`; current uv prints a deprecation warning for that one). See `docs/OFFICE_NETWORK.md` |
| `HTTPS_PROXY`, `HTTP_PROXY`, `NO_PROXY` | a proxy is required | honoured by uv, pip and `httpx` as usual. The simulator's own calls to the shop ignore proxies (`trust_env=False`) |
| `HOME` | Docker (read-only root file system) | compose sets `HOME=/tmp`, so libraries that write a cache have somewhere to write |

## 3. Settings that are not environment variables

| Knob | Value | Where | Notes |
|---|---|---|---|
| Front-end rate limit | 20 actions per 60 s per browser session | `src/rca/ui/app.py` (`RateLimiter`) | Code constant; change it in the code |
| Chat concurrency | 1 request at a time per process (a FIFO gate) | `src/rca/llm/gateway.py` | The upGrad key allows 1 active request across the whole team; a 429 is retried after 2, 4, 8 s, then "model busy" |
| Chat limits | 8,192 tokens in plus out, `max_tokens` 1 to 1,024, 60 requests a minute | `docs/llm/README.md` | Prompts are checked with the exact Qwen3 tokenizer before sending (`src/rca/llm/guard.py`) |
| Response cache and replay | modes `readwrite`, `replay`, `off` | `src/rca/llm/cache.py` (`ResponseCache`, passed to `Gateway(cache=...)`) | Not an environment variable, and **no program turns it on yet** (the agent loop is not built); only the evaluation harness uses it. `docs/REPRODUCE.md` explains replay |
| Embedding batch | at most 16 texts per request, at most 512 tokens per text | `src/rca/rag/embed.py` | Fixed by the hosted service; longer texts are cut at the same token as the local encoder |

## 4. Checking your `.env`: `tools/check_env.py`

It reads a `.env` file (default `./.env`; or `--env FILE`) or the process environment (`--environ`) and prints one verdict line per
variable: the **name** and a short reason, never a value. It reports missing required variables, unknown names (with a "did you mean"
hint), malformed URLs, bad ports, switches, time zones and enum values, and certificate files that do not exist. `--require` lists the
groups that must be complete (`chat`, `embeddings`, `tracing`); without it an incomplete group is a warning, because the app still runs.
Exit code: 0 no error, 1 at least one error, 2 the file cannot be read.

```bash
uv run python tools/check_env.py --env .env.example
```

Real output, run on this repository's `.env.example` (22 Nov 2026). The two `[FAIL]` lines are correct: the certificates are not in
this sandbox, so the files named there do not exist; the two `[note]` lines say the keys are empty, as they are in the template.

```text
Checking .env.example (names and verdicts only; values are never printed)
[ok  ] LLM_BASE_URL: URL looks valid (port 1034)
[ok  ] LLM_MODEL: set
[FAIL] LLM_CA_CERT: certificate file not found (a relative path is read from the folder you run in)
[ok  ] EMBEDDINGS_BASE_URL: URL looks valid (port 1035)
[ok  ] EMBEDDINGS_MODEL: set
[FAIL] EMBEDDINGS_CA_CERT: certificate file not found (a relative path is read from the folder you run in)
[ok  ] RCA_EMBEDDER: valid (auto/local/remote)
[note] EMBEDDINGS_API_KEY: present but empty (treated as not set)
[note] LLM_API_KEY: present but empty (treated as not set)
[warn] group:chat: partly set, missing: LLM_API_KEY; the app runs without AI explanations
[warn] group:embeddings: partly set, missing: EMBEDDINGS_API_KEY; the local encoder is used (RCA_EMBEDDER=auto)
[note] group:tracing: not set (optional unless you pass --require)
RESULT: 2 error(s), 2 warning(s)
```

A file with typos, run with `--require chat` (exit code 1):

```text
[FAIL] LLM_API_KYE: unknown name, no part of this project reads it; did you mean LLM_API_KEY?
[warn] LLM_BASE_URL: does not end in /v1; the upGrad endpoints do, and the code appends only the final path
[FAIL] LLM_CA_CERT: certificate file not found (a relative path is read from the folder you run in)
[FAIL] RCA_WORLD_PORT: must be a whole number between 0 and 65535
[FAIL] group:chat: required but missing: LLM_API_KEY
RESULT: 4 error(s), 1 warning(s)
```

Two limits to know. It checks that a certificate file exists and starts like a PEM certificate; it cannot tell whether it is the right
certificate for the service (chat uses vm04, embeddings vm02; it warns if both variables point to the same file). And it cannot tell
whether a key is valid: only `tools/smoke_endpoints.py` (a live call, from a machine that can reach the services) can.

## 5. Ready-made combinations

| Goal | Set |
|---|---|
| Offline: shop, detector, tools, UI, tests, no AI explanation | nothing (`RCA_EMBEDDER=local` if you want to be explicit) |
| Hosted chat and hosted embeddings (the graded setup) | `LLM_*` and `EMBEDDINGS_*` as in `.env.example`, plus the two certificates |
| Local encoder with hosted chat | `LLM_*`, and `RCA_EMBEDDER=local` |
| Presenter demo | `RCA_DEMO_MODE=1` (or `rca start --demo-mode`); the operator inject, reset and markers routes then answer, and investigations still run |
| Quiet shop (no shoppers), for debugging | `RCA_SIMULATOR=0` |
| Traces in Langfuse | the three `LANGFUSE_*` variables; `RCA_TRACE_CONTENT=1` only if you accept prompt text in the trace (see `docs/OBSERVABILITY.md`) |
| Different ports (a port is busy) | `RCA_WORLD_PORT`, `RCA_INVESTIGATOR_PORT`, `RCA_UI_PORT`; the front end finds the programs through `RCA_WORLD_URL` and `RCA_INVESTIGATOR_URL`, so change them too if the programs are not on the defaults |
| Display times in India | `RCA_DISPLAY_TZ=Asia/Kolkata` (stored times stay UTC) |

## 6. Troubleshooting

| Message or symptom | Cause | Fix |
|---|---|---|
| `rca.core.config.ConfigError: RCA_EMBEDDER must be 'auto', 'local' or 'remote', got ...` (printed as a Python traceback that ends with this line) | a word other than the three (capital letters are fine) | run `check_env.py`; the value is case-insensitive but must be one of the three words |
| `ConfigError: RCA_WORLD_PORT must be a whole number, got 'abc'` | a port written as `8100.0` or `"8100 "` with text | write digits only |
| `RCA_DISPLAY_TZ is not a known time zone` | not an IANA name (`IST`, `India`) | use `Asia/Kolkata`, `UTC`, `Europe/London` |
| The index says `embedder = local` but you set the hosted keys | `.env` was not loaded by `uv run rca ...` | `uv run --env-file .env rca build-corpus --allow-incomplete` |
| "No AI explanation available" banner | `LLM_API_KEY` or `LLM_BASE_URL` empty in the process that started the investigator | start it with `.env` loaded; `check_env.py --environ --require chat` shows what that shell sees |
| `[FAIL] LLM_CA_CERT: certificate file not found` | the path is relative and you run from another folder | use the path as seen from the repository root, or an absolute path |
| Chat works but embeddings fail with a TLS error | the chat certificate (vm04) was used for the embeddings service (vm02) | one certificate per service; see `docs/HANDOFF.md` |
| `.env` values with `#` in them are cut | the smoke tools treat ` #` as a comment start | quote the value, or avoid `#` |
