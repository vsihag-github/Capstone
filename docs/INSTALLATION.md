# Installation

Status: **verified by running on 22 Nov 2026 (Linux x86_64, Python 3.12.3, uv 0.11.32)** in a fresh clone with a fresh `.venv`: the uv route,
`rca setup-model`, the catalog, the history, the corpus, starting the two programs and the front end, and the unit tests. The pip route is
marked below with what was run. **macOS and Windows were not run**; those notes come from the project's earlier hand-offs and are marked
as such. The live upGrad and Langfuse services cannot be reached from the sandbox this was written in, so every step that needs a key is
marked "needs keys" and was not run. All data is synthetic.

Time and size numbers are from one 4-core Linux sandbox on one day; treat them as a guide.

## 1. What you need

| Need | Detail |
|---|---|
| Python **3.12** | Pinned by `.python-version`. Python 3.13 may work, **3.15 does not** (the `onnxruntime` library has no wheel for it yet: see the troubleshooting table). |
| `uv` | The installer and runner (https://docs.astral.sh/uv/). Tested with 0.11.32. `uv` reads `.python-version` and uses a matching Python. |
| `git` | To clone the repository. |
| Network (first install only) | `pypi.org` (packages, pinned and hash-checked by `uv.lock`) and `huggingface.co` (the two model files below). After that the offline parts need no network. |
| Disk | About 1 GB: `.venv` 739 MB, `models/` 139 MB, `data/` 113 MB after the steps below (measured). |
| Node 22 (optional) | Only to rebuild the CSS (`cd ui && npm install && npm run build:css`) and to run the browser tests. Not needed to run the programs; the built files are committed. |
| Keys and certificates (optional) | Only for the hosted chat and embeddings endpoints. Without them everything runs, with no AI explanation. See `docs/CONFIGURATION.md` and `docs/HANDOFF.md`. |

On a company laptop or network, read `docs/OFFICE_NETWORK.md` first (HTTPS inspection, blocked package index, blocked raw-IP ports).

## 2. Get the code

```bash
git clone https://github.com/deepak-m1shra/agentic-ai-capstone.git
```

```bash
cd agentic-ai-capstone && git checkout feature/upgrad-endpoints
```

## 3. Install the packages (uv route, recommended)

```bash
uv sync --group ui
```

This creates `.venv/` with the pinned packages, the development tools and Streamlit (the front end). Use `--locked` (as CI does) to make it
fail instead of updating `uv.lock`: `uv sync --locked --group ui`. Expected end of the output (versions come from the lock file):

```text
 + uvicorn==0.54.0
 + watchdog==7.1.1
 + websockets==17.4
 + wrapt==2.5.2
```

Check the Python it chose:

```bash
uv run python --version
```

```text
Python 3.12.3
```

From here on every command starts with `uv run`, which uses `.venv` without activating it. In VS Code choose the interpreter `.venv`
(Command Palette, "Python: Select Interpreter").

### The pip route (if you cannot use uv)

Needs Python 3.12 on the path. This route does **not** use `uv.lock`, so versions are whatever pip resolves today: expect small
differences, and use uv for anything you want to compare with the recorded results.

```bash
python3.12 -m venv .venv
```

```bash
source .venv/bin/activate
```

```bash
pip install -e . pytest pytest-asyncio ruff -r requirements-ui.txt
```

Then run the commands below without the `uv run` prefix. 

Run on 22 Nov 2026: the install took about 24 seconds, `rca spec-check` printed `18 of 18 checks passed`, and a sample of 49 unit tests
(`test_config.py`, `test_cli.py`, `test_world.py`) passed. It resolved newer versions than the lock file (for example fastapi 0.165.0 against
the locked 0.163.0, numpy 2.5.5 against 2.5.4): this is the drift the lock file exists to prevent. The full suite was not run on the pip route.
`pyarrow` and `playwright` (in the uv `dev` group) are not in this command; only `tools/make_seed.py` and the browser tests need them.

### Operating-system notes

| System | Notes |
|---|---|
| Linux | The route above is the one that was run. |
| macOS | Same commands (not run here). For an unattended demo keep the machine awake with the lid open: `caffeinate -dims uv run rca start` (from `README.md`). |
| Windows | Not run here. Use PowerShell. Activate a pip venv with `.venv\Scripts\Activate.ps1`. Set a variable for one command with `$env:NAME = "value"`. For HTTPS inspection use `$env:UV_SYSTEM_CERTS = "1"; uv sync --group ui` (`docs/OFFICE_NETWORK.md`). Paths in `.env` may use forward slashes. If you use WSL, work inside the Linux file system, not `/mnt/c`, or the databases are slow. |

## 4. Fetch the models once: `rca setup-model`

```bash
uv run rca setup-model
```

```text
downloaded and verified into models/bge-small-en-v1.5.
downloaded and verified the Qwen3 tokenizer into models/qwen3-8b.
```

(took about 8 seconds on the sandbox's connection). It downloads two things from Hugging Face, each pinned to one revision and
checked against a SHA-256 hash. A file that does not match is **deleted** and the command fails; nothing is downloaded at run time.

| File | Used for | Size | Source revision | SHA-256 (start) |
|---|---|---|---|---|
| `models/bge-small-en-v1.5/model.onnx` | the local embedder (BAAI/bge-small-en-v1.5, MIT) | 133,093,490 bytes | `5c38ec7c405e` | `828e1496d7fa...` (full value in `src/rca/setup_model.py`) |
| `models/bge-small-en-v1.5/tokenizer.json` | the same encoder's tokenizer, and the 512-token guard for the hosted embeddings | 711,396 bytes | same | `d241a60d5e8f...` (recorded in the committed `MANIFEST.json`) |
| `models/qwen3-8b/tokenizer.json` | exact token counting for the chat model (Qwen/Qwen3-8B, Apache-2.0; only the tokenizer, not the model) | 11,422,654 bytes | `b968826d9c46` | `aeb13307a71a...` (full value in `src/rca/setup_model.py`) |

Running it again is safe:

```text
nothing to do: model files present and verified (models/bge-small-en-v1.5)
nothing to do: Qwen3 tokenizer present and verified (models/qwen3-8b/tokenizer.json)
```

The model is needed for: building the retrieval index with the local embedder, the knowledge-base page, exact token counts and the tests
that use the real tokenizer (they skip if it is missing). If you only want the hosted embeddings, you still need the Qwen tokenizer.

## 5. Check the specification, then build the shop's data

The shop is synthetic. Its catalog and a week of history are generated from the specification in `spec/`, with fixed seeds, so every
machine gets the same data. These three commands take about 1 minute together.

```bash
uv run rca spec-check
```

```text
spec-check: 18 of 18 checks passed (all good)
```

```bash
uv run rca build-catalog
```

```text
wrote data/catalog.db: 10000 products, 5000 queries, 1000000 candidates
seeded share from public data: products 17.8%, queries 19.2%
```

(8.5 s, writes `data/catalog.db`, 50 MB.)

```bash
uv run rca backfill
```

```text
Done: 7.0 days of history. Check it with `rca kpi`.
```

(17 s, writes `data/telemetry.db`, 56 MB. The history ends at the moment you run it, so times differ on every machine; the numbers do not
differ in kind.) Look at the result:

```bash
uv run rca kpi --last 3
```

```text
bucket start (UTC)     sessions          kpi  click_share cart_per_cli timeout_rate checkout_sta checkout_com
2026-11-22 20:50             3,714        9.07%       64.54%       14.06%        0.04%       57.51%       90.95%
2026-11-22 20:55             3,556        9.67%       64.82%       14.92%        0.00%       53.78%       85.42%
2026-11-22 21:00             3,561        9.35%       63.21%       14.79%        0.02%       52.79%       90.56%
```

The KPI (search-to-order conversion, 5-minute buckets) sits near 9%, which is the specification's baseline.

## 6. Build the knowledge base (the incident-records corpus)

```bash
uv run rca build-corpus --allow-incomplete
```

```text
WARNING: pilot-only corpus; team-authored records and human review are still missing
wrote data/corpus.db (corpus version 72e4a82628fb6cde6f533cb9bec9dc4f4a3ca60346aff322da9816a34d6ca56e)
```

(29 s with the local embedder on 4 cores, 6.8 MB.) The warning is expected and honest: the records are generated and have not had a human
review. `--allow-incomplete` is the flag that acknowledges it. Then the two checks CI runs:

```bash
uv run python -m rca.corpus --check
```

```text
Draft corpus passes structural checks; human review remains pending.
```

```bash
uv run python -m rca.corpus.audit
```

```text
0 of 1000 records have at least one finding; 0 have a blocker.
```

With the hosted embeddings configured (needs keys) the same command builds the index with them; remember that `rca` does not read `.env`
by itself: `uv run --env-file .env rca build-corpus --allow-incomplete` (see `docs/CONFIGURATION.md`).

## 7. Check the machine

```bash
uv run rca preflight
```

```text
[ok  ] python: Python 3.12.3 (needs 3.12 or newer)
[ok  ] data folder: data is writable
[ok  ] world port: 8100 is free
[ok  ] investigator port: 8200 is free
[ok  ] embedding model: model files present and verified
[warn] language model: LLM_API_KEY and LLM_BASE_URL not set (the app still runs, without AI explanations)
Ready.
```

The `[warn]` line is normal without keys.

## 8. Start the programs and the front end

```bash
uv run rca start
```

```text
Both programs are running (Ctrl-C stops both):
  world         http://127.0.0.1:8100
  investigator  http://127.0.0.1:8200
No model variables: LLM_API_KEY and LLM_BASE_URL not set. Running without AI explanations (the evidence labels still work).
```

Add `--demo-mode` for the presenter setup (investigations wait for the presenter to press Start). The command stays in the foreground; use a
second terminal for what follows. Check both programs:

```bash
curl -s http://127.0.0.1:8100/healthz
```

```text
{"status":"ok","program":"world"}
```

```bash
curl -s http://127.0.0.1:8200/healthz
```

```text
{"status":"ok","program":"investigator"}
```

Then the Streamlit front end, in a third terminal:

```bash
uv run python -m rca.ui
```

```text
  You can now view your Streamlit app in your browser.

  URL: http://127.0.0.1:8501
```

```bash
curl -s http://127.0.0.1:8501/_stcore/health
```

```text
ok
```

Open http://127.0.0.1:8501. The pages are described in `README.md`. In the first minutes the detector's monitors say "learning". To see
the system react, inject a scripted incident from the **Demo controls** page, or `uv run rca inject CL-01` (list them with
`uv run rca inject --list`) and `uv run rca inject --reset` to put the shop back. The routes behind these are in `docs/API.md`.

## 9. Run the tests

The unit tests need no network and no keys:

```bash
uv run pytest tests/unit -m "not owed" -q
```

```text
1355 passed in 382.24s (0:06:22)
```

(that count is from 22 Nov at the start of this documentation stream; yours changes as tests are added. The time was measured while the programs and other jobs
were running on the same 4 cores; on a quiet machine expect less. CLAUDE.md says about 1 minute for a fast laptop.)

The whole suite, which also starts real servers and builds the full catalog:

```bash
uv run pytest -m "not owed" --ignore=tests/browser -q
```

FULL_RESULT_PLACEHOLDER

`-m "not owed"` skips the edge-case stubs that are still owed and fail on purpose; plain `uv run pytest` includes them. The browser tests
(`tests/browser`) need Node (`cd ui && npm install`) and Chromium (`RCA_CHROMIUM` can point at one); they were not run for this page. The style check:

```bash
uv run ruff check src tests tools
```

```text
All checks passed!
```

The same three checks and the Docker steps run as one script on a clean clone: `tools/clean_machine_test.sh` (see `docs/DEPLOYMENT.md`).

## 10. Verification checklist

| # | Check | Expected | Where |
|---|---|---|---|
| 1 | `uv run python --version` | 3.12.x | section 3 |
| 2 | `uv run rca setup-model` | two "verified" lines | section 4 |
| 3 | `uv run rca spec-check` | `18 of 18 checks passed` | section 5 |
| 4 | `rca build-catalog`, `rca backfill` | 10,000 products; 7.0 days of history | section 5 |
| 5 | `rca build-corpus --allow-incomplete`, `rca.corpus.audit` | an index written; `0 of 1000 records have at least one finding` | section 6 |
| 6 | `uv run rca preflight` | `Ready.` | section 7 |
| 7 | `curl` both `/healthz`, then the UI health | `status ok` twice and `ok` | section 8 |
| 8 | the unit tests | all pass | section 9 |
| 9 | (needs keys) `uv run python tools/smoke_endpoints.py` | `RESULT: chat PASS, embeddings PASS` | `docs/HANDOFF.md` |

## 11. Troubleshooting

| Symptom (exact text where it is short) | Cause | Fix |
|---|---|---|
| `onnxruntime ... doesn't have a source distribution or wheel for the current platform` (Python 3.15) | uv picked a Python newer than the libraries support | `rm -rf .venv`, then `uv sync --python 3.12 --group ui`; `.python-version` pins 3.12 on the current branch |
| An old `.venv` keeps the wrong Python or wrong packages after a pull | the environment was built before `.python-version` or `uv.lock` changed | delete it (`rm -rf .venv`; Windows: `Remove-Item -Recurse -Force .venv`) and run `uv sync --group ui` again |
| `SSL: CERTIFICATE_VERIFY_FAILED` or `invalid peer certificate` while installing or downloading models | the company network inspects HTTPS | `UV_SYSTEM_CERTS=1 uv sync --group ui` (older uv: `UV_NATIVE_TLS=1`). Never turn verification off. `docs/OFFICE_NETWORK.md` |
| `warning: The UV_NATIVE_TLS environment variable is deprecated` | an old variable name in your shell | harmless; use `UV_SYSTEM_CERTS=1` |
| uv cannot download packages and only a company mirror works | `pypi.org` is blocked | `docs/OFFICE_NETWORK.md` section 3 (temporary, never committed) |
| `setup-model failed: ... does not match its expected SHA-256; the file was deleted. Try again.` | a corrupted or intercepted download | run it again; if it repeats, the network is rewriting the file: see the TLS row |
| `Cannot start: already in use: port 8100 (world)` | another program (or an older `rca start`) holds the port | stop it, or set `RCA_WORLD_PORT` / `RCA_INVESTIGATOR_PORT` (`docs/CONFIGURATION.md`) |
| The home page says "There is no catalog yet. Run `rca build-catalog`" | step 5 was skipped, or `RCA_DATA_DIR` differs between commands | run it with the same data folder, `uv run rca build-catalog` |
| `telemetry.db holds 0.0 of 7 days of history: run rca backfill` | the history step was skipped | `uv run rca backfill`, or `uv run rca start --backfill-if-needed` |
| Monitors stay on "learning" | the detector needs enough history | run the backfill; wait a few minutes after a start |
| `rca build-corpus` says `embedder = local` although you set the hosted keys | `uv run rca` does not read `.env` | `uv run --env-file .env rca build-corpus --allow-incomplete` |
| `ConfigError: RCA_... must be ...` (a traceback) | a malformed setting in the environment | `uv run python tools/check_env.py` names the variable |
| `The front end needs Streamlit: pip install -r requirements-ui.txt` | installed without the `ui` group | `uv sync --group ui` |
| Tests skip with "no Chromium available" | browser tests need Chromium | `RCA_CHROMIUM=/path/to/chrome`, or skip `tests/browser` |
| Smoke test: TLS or `SSLError` | wrong certificate for that service | chat = vm04, embeddings = vm02 (`docs/HANDOFF.md`) |
| Smoke test: HTTP 401 | the network is fine; the key or URL is wrong for your group | re-copy the key; groups 046-065 use port 1034 |
| Smoke test: "cannot reach the endpoint" or a timeout (not a 401) | a raw IP and a non-443 port (`103.42.50.41:1034`, `:1035`) are blocked by many firewalls and sandboxes | try another network or a hotspot before suspecting the keys |
| Smoke test: HTTP 429 | a teammate is using the shared key (1 active request per key) | wait and rerun |

## 12. Next

| To | Read |
|---|---|
| Put keys and certificates in `.env`, check them | `docs/CONFIGURATION.md`, `tools/check_env.py` |
| Run in Docker | `docs/DEPLOYMENT.md` |
| Call the programs, or read the Python modules | `docs/API.md` |
| Turn on traces | `docs/OBSERVABILITY.md` |
| Recompute the results from a clean clone | `docs/REPRODUCE.md` |
