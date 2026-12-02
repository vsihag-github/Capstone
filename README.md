# rca-shop-investigator

A **synthetic** e-commerce shop (the world) and a separate investigator that detects conversion drops, collects read-only
published evidence, and ranks possible explanations. All shop data is simulated. The build plan in `rca-capstone-plan` is
the source of truth; see [progress](docs/PROGRESS.md), [deviations](docs/deviations.md), and the
[investigator details](docs/agent/README.md) for current implementation status.

> **Current boundary:** A confirmed *drop* is not a confirmed *cause*. Model rankings are hypotheses. Historical RAG
> matches are context, not evidence that this incident has the same cause. The current workflow can save an explicitly
> **inconclusive** report; it does not produce an approved remediation plan or execute repairs.

## 1. Prepare a local installation

From the repository root, with Python 3.12+ and `uv` installed (the package registry is configured in `pyproject.toml`):

```bash
uv sync
uv run rca setup-model          # download the pinned embedding model once and verify its hash
uv run rca spec-check
uv run rca preflight            # inspect local readiness; this check is still being expanded
```

On a new data directory, create the shop catalog and seven days of synthetic, fault-free history **before** starting:

```bash
uv run rca build-catalog
uv run rca backfill             # takes time; do not repeat against an active shop
```

Alternatively, after building the catalog, `uv run rca start --backfill-if-needed` generates history if none exists. It
**does not** fix partially populated history: check the warning and investigate rather than deleting existing incident data.
`data/` holds persistent local databases and logs; restarting is not a clean slate. Do not delete it to clear a live demo.

### Model and RAG configuration

For an actual model-ranked investigation, configure an authorized HTTPS OpenAI-compatible model endpoint **locally**:

```bash
uv run rca configure-model          # interactive: key is entered without echo, stored in ignored data/ (mode 600)
uv run rca configure-model --check  # checks local settings without printing the key
```

Or use `LLM_BASE_URL`, `LLM_API_KEY`, optional `LLM_MODEL` (default `Qwen/Qwen3-8B`), and optional `LLM_CA_CERT` in the
process environment. Environment values take precedence over local settings. Never put keys in commands, commits, or
issue comments. Without a configured endpoint the apps still run, collect evidence, and show a no-AI banner; they cannot
produce a model ranking.

Optional Langfuse tracking (no new Python dependency) exports **metadata only** for every gateway HTTP attempt and retry,
as one OpenTelemetry span per attempt. (Langfuse Cloud shut down its older ingestion API on 2026-11-16; OTLP is the supported path.)

```bash
# .env  (git-ignored; keep both keys out of commands, commits and chat)
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_BASE_URL=https://us.cloud.langfuse.com   # your project's region; with none set, the EU https://cloud.langfuse.com
```

```bash
uv run --env-file .env --no-sync rca start
```

`LANGFUSE_HOST` still works as the older name for the base URL. Keys sent to the wrong region are rejected with HTTP 401,
which the log reports. On start, the log says `Langfuse metadata export enabled for <host>`.

Set both keys to enable it; without them the feature is off. The exporter sends an investigation-linked trace ID,
model, purpose, attempt number, outcome, duration and token usage when available. **No prompts, responses, or model keys
are sent to Langfuse.** Local `llm_calls` and redacted investigator events remain the primary audit trail. Langfuse
failures are logged as warnings with the HTTP status and never block an investigation (but an unreachable host can add up to 1.5
seconds per attempt). Restart `rca start` after changing these environment values; the offline scripted tests do not
require Langfuse. Attempts share one trace per investigation within a running process; restarting may create a new
trace for a resumed investigation.

RAG needs the pinned embedding model **and a dated corpus index** in the **same data directory** as the running apps.
Once the corpus passes checks, build its index before starting the investigator:

```bash
uv run rca build-corpus --check
uv run rca build-corpus
```

The corpus is still a pilot: team-authored records and human review are outstanding. If the strict check reports those
missing records, for local exploration **only** use `uv run rca build-corpus --allow-incomplete` (writes `data/corpus.db`),
and do not describe that as a reviewed/accepted corpus. Keep dated sources, incident cutoff, and provenance intact. If
retrieval is unavailable or returns no historical matches, do not invent any. RAG only runs **after** a model ranking
passes code-owned evidence and citation validation; simply injecting an incident does not guarantee RAG will run.

## 2. Start the live synthetic shop

```bash
uv run rca start                # terminal A; world at http://127.0.0.1:8100, investigator at http://127.0.0.1:8200
# Avoid --demo-mode for end-to-end tests: it queues episodes but currently does not auto-collect evidence.
```

Leave terminal A running. Open the [shop](http://127.0.0.1:8100/store),
[live shop metrics](http://127.0.0.1:8100/store/metrics), and
[investigations](http://127.0.0.1:8200/investigations). `/healthz` on each port checks process readiness; it does not
assert a healthy baseline, configured model, or completed investigation. Run `uv run rca kpi --last 12` in another terminal
to inspect final KPI buckets. By default the simulator generates shoppers. `RCA_SIMULATOR=0` turns it off, so there will
be no new simulated traffic for the detector to evaluate.

For a continuous demo on macOS, keep the lid **open** and use `caffeinate -dims uv run rca start`. Sleep pauses shoppers
and telemetry; missing minutes are not backfilled or silently treated as healthy. Ctrl-C stops both programs gracefully.
If ports are occupied, set `RCA_WORLD_PORT` and `RCA_INVESTIGATOR_PORT` in **both** terminal environments; `rca inject`
can also take `--port` for a non-default world port. `RCA_DATA_DIR` selects a separate local data directory, but its
catalog, history, corpus index, and model settings must be prepared there too. Never point an exploratory run at an
existing live data directory expecting isolation.

## 3. Inject and inspect an incident

In terminal B, while the shop is running:

```bash
uv run rca inject --list                # available CL-xx scenarios (including demo roles)
uv run rca inject CL-01 --preview      # read-only: proposed changes, decoys, quirks, artifacts
uv run rca inject CL-01                # mutate ONLY the running synthetic shop
# Replace CL-01 with an ID from --list; e.g. preview CL-05 before trying that scenario.
```

One injection at a time: a second active injection is refused (HTTP 409). A successful injection publishes an episode
marker and queues a new investigation, usually within the investigator's 30-second poll. A provisional five-minute drop
may appear earlier, but collection **waits for a real alarm on final detector buckets**. Finality, baseline availability,
traffic volume, effect size, and detector state affect timing; some incidents never alarm. Once alerted, the investigator
collects tool evidence, re-tests with fresh final data, and either requests human review or (if a supported ranking
validates) retrieves pre-incident references and saves an **inconclusive** evidence report. Use the investigation detail page for tool results, unavailable/provisional signals, model validation, historical hints,
and report limitations. `--demo-mode` suspends the automatic collector; a presenter Start control is not currently wired,
so use normal `rca start` for the full workflow. Do **not** interpret a matching runbook or past
incident as a confirmed cause or an authorized fix.

To end this synthetic episode and return the shop to baseline:

```bash
uv run rca inject --reset
# Wait at least five minutes after reset before injecting a different scenario (otherwise HTTP 409).
```

Reset preserves audit/evidence history and closes the prior episode's open incidents and investigations; it does not
rewrite an old result into a diagnosis. For a *single waiting detector incident* only, `uv run rca close-incident <id>`
previews selective manual closure; `--reason 'demo ended' --confirm` closes it without resetting the shop. Use the
numeric detector ID, **not** the CL-xx scenario label. This does not clear an active detector alarm or force a new one.

## 4. Fast, isolated workflow rehearsal (no live injection)

For a no-wait end-to-end **offline** test without changing the running shop, its database, or its UI:

```bash
uv run python tools/fast_workflow.py          # generic KPI-only drop -> honest model abstention -> human review
uv run python tools/fast_workflow.py --rag    # synthetic price evidence -> validated hypothesis -> dated RAG -> report
```

These commands use disposable telemetry and a **scripted model**, not your configured endpoint. They print a `file://`
HTML snapshot: open it locally. It has an OFFLINE SYNTHETIC TEST banner and disabled controls. The `--rag` run copies the
existing `data/corpus.db` into its isolated directory (build it first), retrieves at most three pre-incident hints, and
ends with `report_ready`, `outcome=inconclusive`, `validated=false`. It does **not** test a live CL-05 injection, real model,
verified diagnosis, or remediation. For a shorter detector-only smoke test: `uv run python tools/fast_alarm.py`.

## 5. Tests and UI assets

```bash
uv run pytest tests/integration/test_fast_workflow.py -q  # both offline modes and evidence gates
uv run pytest -m "not owed"                      # implemented tests; may take a while
uv run ruff check src tests tools
```

The full `uv run pytest` also includes generated `owed` edge-case stubs not yet implemented. Browser accessibility tests
need `cd ui && npm install` once (axe from `ui/node_modules`). Node is **not** needed to run the apps. Rebuild the
committed CSS/vendor assets only if changing the UI: `cd ui && npm run build:css && npm run build:vendor`.
