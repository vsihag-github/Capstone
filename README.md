# rca-shop-investigator: an autonomous root-cause investigator for a synthetic online shop

A simulated e-commerce shop (the world) and a separate investigator that notices a conversion drop, collects read-only
evidence with typed tools, asks a small hosted language model (Qwen3-8B, 8,192-token window) to rank possible causes, and checks every
claim in code before it writes a report. The shop is simulated, so the true cause of every test incident is known and the
investigator can be scored against it. (The shop is simulated; about a fifth of its product titles and search queries are real public
text from two open datasets, see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md); everything else is generated.) Built for the upGrad / IIT Kharagpur capstone, Track B.

> The boundary that shapes everything. A confirmed *drop* is not a confirmed *cause*. The model proposes an order of causes; code
> labels the evidence, re-tests the drop on fresh data, validates every citation and decides what may be reported. Historical records
> from retrieval are context, not evidence about the current incident. The system saves an explicitly inconclusive hypothesis
> report when the cause is not established; it does not execute repairs.

| Read this | For |
|---|---|
| [docs/PROJECT_GUIDE.md](docs/PROJECT_GUIDE.md) | the whole project end to end: idea, design, evaluation, what is done and what is next |
| [docs/HANDOFF.md](docs/HANDOFF.md) | what is done, what is open and who needs to do what, for whoever takes this over |
| [docs/CHANGES.md](docs/CHANGES.md) | every change made on the evaluation and submission branch, with the reason |
| [docs/deviations.md](docs/deviations.md) | each departure from the plan, dated, with numbers |
| [docs/README_DELIVERABLES.md](docs/README_DELIVERABLES.md) | where each submission deliverable lives and its state |
| [docs/review/EVAL_PLAN_THEIRS.md](docs/review/EVAL_PLAN_THEIRS.md) | the evaluation plan, written before any run |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md), [docs/OBSERVABILITY.md](docs/OBSERVABILITY.md) | Docker and Langfuse tracing |
| [docs/review/GAPS.md](docs/review/GAPS.md), [docs/review/CRITIC_SUBMISSION.md](docs/review/CRITIC_SUBMISSION.md) | known gaps and an independent review |

## Status (29 Nov 2026)

Working and tested: the shop and fault injector, the detector, 13 read-only tools, the checklist, the re-test, model ranking with
citation validation and repair, retrieval hints, the htmx console, a read-only Streamlit viewer, Langfuse tracing, Docker, and the
evaluation harness with two frozen gold sets (80 and 60 incidents).

The held-out evaluation of this investigator was run once (29 Nov, 60 unseen incidents): it passes 0.43 [0.32, 0.55] against 0.73
[0.62, 0.83] for the rule-based baseline on the same incidents, so the verdict is rules better. The main gap is abstention (it says
"can't tell" correctly 40% of the time, against 85% for the baseline). Reasoning and retrieval are measured separately; everything is in
[docs/EVALUATION_REPORT.md](docs/EVALUATION_REPORT.md). Numbers in `docs/EVAL_METRICS.md` belong to a different implementation (the
"other line", `deepak-m1shra/agentic-ai-capstone`) and are labelled as such there.

Still open: nobody has reviewed the failure-taxonomy labels yet (they are code pre-labels), the demo video has not been checked for
out-of-date content, and the pull request is not merged. The full list is in [docs/HANDOFF.md](docs/HANDOFF.md).

Track B limits and where this line stands: at most 10 model calls per investigation (set to 10; it was 12); output at most 1,024
tokens per call (enforced by the endpoint and the client); corpus 500 to 2,000 documents (473, below the minimum, see
[deviations](docs/deviations.md)); 60 to 100 gold items frozen before the run (80 and 60); no frontier model in the evaluated system;
Streamlit front end (read-only viewer added; approvals stay in the htmx console).

## Verify it works in a few minutes (no keys needed)

For a new contributor, a grader or an agent asked to check the repository. Python 3.12 and `uv` are the only prerequisites (Docker for the
last step). Each command should end as described:

```bash
uv sync                      # installs from the committed lock, public PyPI only; no errors
uv run rca spec-check        # ends with: spec-check: 18 of 18 checks passed (all good)
uv run rca setup-model       # downloads the pinned embedding model once; ends with: downloaded and verified
uv run rca preflight         # ends with: Ready.  (a warning that no language model is configured is expected without keys)
uv run pytest tests/unit/test_submitted_freeze.py tests/unit/test_eval_retrieval.py tests/meta/test_docker_files.py -q   # offline tests pass
docker compose up --build -d && docker compose ps    # shop, investigator, ui: healthy; init: exited (0)
```

Then open http://127.0.0.1:8100/store (the shop), http://127.0.0.1:8200/investigations (the console) and http://127.0.0.1:8501 (the viewer).
The pages are empty until an incident exists; how to create one, what each page should show over time, and a form to report back is in [docs/VALIDATION_HANDOFF.md](docs/VALIDATION_HANDOFF.md). The viewer's own "Start here" page explains itself.
Without keys the investigator collects evidence but cannot rank causes; with keys it runs the full path. Some tests of the full suite fail on
a clean machine and did before the changes of this branch (see `docs/CHANGES.md`). Where each result in the reports comes from:
`docs/EVALUATION_REPORT.md` and `docs/review/results/`.

## Quick start

### With Docker (shop 8100, investigator 8200, Streamlit viewer 8501, all bound to 127.0.0.1)

```bash
cp .env.example .env             # fill LLM_*, EMBEDDINGS_*, LANGFUSE_* as needed; empty keys still start the apps
docker compose up --build -d     # the one-shot init builds the catalog and seven days of synthetic history
docker compose ps                # shop, investigator, ui: healthy; init: exited (0)
curl -fsS http://127.0.0.1:8100/healthz && curl -fsS http://127.0.0.1:8200/healthz
open http://127.0.0.1:8200/investigations     # the console;  http://127.0.0.1:8501 is the viewer
docker compose down              # keeps the data volume; add -v to delete the synthetic data
```

Details, certificates and the optional corpus index in the container: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

### Without Docker

Python 3.12 and `uv`:

```bash
uv sync
uv run rca setup-model          # downloads the pinned embedding model once and checks its hash (the offline fallback encoder)
uv run rca spec-check
uv run rca build-catalog        # the shop catalog
uv run rca backfill             # seven days of fault-free history; takes time; do not repeat on an active shop
uv run rca start                # shop http://127.0.0.1:8100, investigator http://127.0.0.1:8200
```

`data/` holds persistent local databases and logs: restarting is not a clean slate, so do not delete it to clear a live demo.
For a long demo on macOS keep the lid open and use `caffeinate -dims uv run rca start`; sleep pauses shoppers and telemetry, and
missing minutes are not backfilled. If ports are taken, set `RCA_WORLD_PORT` and `RCA_INVESTIGATOR_PORT` in both terminals.

The read-only Streamlit viewer (incidents, monitors, investigations, evidence, events; it never writes) is not part of the locked
dependencies; `--with` adds it for one run and leaves the repository unchanged. Start `rca start` first, then in another terminal:

```bash
uv run --with streamlit streamlit run src/rca/ui/streamlit_app.py     # http://localhost:8501; INVESTIGATOR_URL and RCA_DATA_DIR if non-default
```

## Configuration (`.env`, copied from `.env.example`; never commit keys)

| Variables | Purpose |
|---|---|
| `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` (default `Qwen/Qwen3-8B`), `LLM_CA_CERT` | the upGrad-hosted chat endpoint. Without it the apps run, collect evidence and show a no-model banner |
| `EMBEDDINGS_BASE_URL`, `EMBEDDINGS_API_KEY`, `EMBEDDINGS_MODEL`, `EMBEDDINGS_CA_CERT` | the upGrad-hosted embeddings endpoint (`bge-small-en-v1.5`, 384 dimensions) |
| `RCA_EMBEDDER` | `auto` (hosted when configured, else the local ONNX model), `remote` (hosted only; fails loudly), `local` (offline) |
| `LANGFUSE_BASE_URL`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | tracing; all three set, or tracing is off |
| `RCA_TRACE_CONTENT` | `1` attaches scrubbed prompt and reply text to spans (off by default) |
| `RCA_DATA_DIR` | where databases and logs live (default `./data`) |

TLS verification stays on. Keys never go in commands, commits or logs. Check both endpoints without printing a key:

```bash
uv run --env-file .env python tools/check_endpoints.py     # one tiny chat call, one embeddings call, hosted vs local vectors
```

## Retrieval (RAG)

Retrieval needs a dated corpus index in the same data directory as the running apps:

```bash
uv run rca build-corpus --check
RCA_EMBEDDER=remote uv run --env-file .env rca build-corpus --allow-incomplete    # writes data/corpus.db
```

The corpus is a pilot: 473 documents (450 scripted incident records and 23 reference documents); the 50 hand-written records of the
plan were never supplied, so the strict check fails and `--allow-incomplete` is needed. Do not describe it as reviewed. Retrieval
runs only after a model ranking has passed validation, and returns at most three dated, pre-incident references that are labelled
"hints, not evidence". If the index or the endpoint is missing, nothing is invented.

## Run an incident

```bash
uv run rca inject --list                # the CL-xx scenarios
uv run rca inject CL-01 --preview       # read-only: proposed changes, decoys, quirks, artifacts
uv run rca inject CL-01                 # changes only the running synthetic shop; one injection at a time (a second gets HTTP 409)
uv run rca inject --reset               # end the episode; wait five minutes before the next scenario
```

A successful injection publishes an episode marker and queues an investigation within the 30-second poll. Collection waits for a
real alarm on final detector buckets, then the investigator runs the checklist, re-tests with fresh data, and either asks for human
review or, if a ranking validates, adds historical hints and saves an inconclusive hypothesis report. The detail page shows every
tool result, unavailable or provisional signal, validation, hint and limitation. A matching runbook or past incident is not a
confirmed cause or an authorized fix. `uv run rca close-incident <id>` closes one waiting detector incident (use the numeric
detector id, not the CL-xx label); reset keeps the audit history.

Offline rehearsals that change nothing in the running shop and use a scripted model:

```bash
uv run python tools/fast_workflow.py --rag     # synthetic price evidence -> validated hypothesis -> dated hints -> report
uv run python tools/fast_alarm.py              # detector-only smoke test with a fake clock
```

## Tracing (Langfuse)

One trace per investigation: a root span `investigation`, with a `tool:` span per tool call, an `llm:` generation per model attempt
(with token counts) and an `event:` span per stored step. No keys and no prompt text unless `RCA_TRACE_CONTENT=1`. Produce traces
with `bash tools/langfuse_demo_traces.sh 3` (needs the endpoints) or run the app with
`uv run --env-file .env --with 'langfuse==5.2.0' rca start`. Making a trace public is done per trace in the Langfuse UI.
Five public traces from the held-out run (two passed, three failed) are listed in [docs/OBSERVABILITY.md](docs/OBSERVABILITY.md).

## Evaluation

The harness (`src/rca/harness/`) scores a system on frozen, synthetic gold sets: `eval/` (80 incidents: 20 dev, 60 held-out) and
`eval_b/` (60 fresh incidents, a second held-out set). Each item names the true cause only in sealed truth files that the system never
sees. Scoring follows `spec/scoring_policy.toml`, whose hash is recorded in every frozen configuration. A held-out run is possible
only once per system, from a committed frozen configuration and a tagged set, and the guard checks the manifest root, the policy hash
and (for this line's system) the exact source tree.

```bash
uv run python -m rca.harness.freeze --verify                 # root b942c929…
uv run python -m rca.harness.fresh --verify --out eval_b     # root 6f96f300…
uv run --env-file .env python tools/eval_run.py --split dev --system submitted --fresh
```

How the evaluation works, in three layers (retrieval, reasoning, final result), what is compared with what, how failures are
classified and what is still to run: [docs/PROJECT_GUIDE.md](docs/PROJECT_GUIDE.md) section 8 and
[docs/review/EVAL_PLAN_THEIRS.md](docs/review/EVAL_PLAN_THEIRS.md).

## Tests and checks

```bash
uv run pytest -m "not owed" --ignore=tests/browser -q      # implemented tests (several minutes)
uv run ruff check src tests tools
uv run rca spec-check
```

Plain `uv run pytest` also collects generated `owed` stubs that fail by design. A few tests fail on a clean machine and did before the
changes of this branch (listed in `docs/CHANGES.md`, "Known limitations"). Browser accessibility tests need `cd ui && npm install`
once; Node is not needed to run the apps.

## Next steps

To finish the submission (in this order)
1. Commit the held-out result files (aggregates only) to `docs/review/results/`; the run itself is done.
2. The paired comparison with the rule-based baseline, the failure-taxonomy counts (a person confirms the labels) and the guardrail
   items are produced from that run.
3. Real Langfuse traces from the dev and held-out runs are made public, one per trace, and their links recorded.
4. The evaluation report and the 12-page technical report are rewritten from the committed result files and replace the old PDFs.
5. The demo is updated where it shows old numbers or the old 12-call limit.
6. The branch `evals_langfuse_submission` is merged into `main` by pull request.

Known gaps worth closing next
- Corpus: 473 documents, below the minimum of 500 (the plan's 50 hand-written records were never supplied).
- Guardrails: there is no refusal policy or personal-data handling. Five offline tests check the ranking gate against instructions planted in
  tool results (`tests/unit/test_injection_guardrails.py`), but with a scripted model; the real model has not been tested against injection.
- Validity of the baseline: run the rule-based system on dev in this repository and confirm it matches the numbers of the other
  implementation, because the paired comparison uses its rows from a different simulator.
- A few tests fail on a clean machine ([docs/CHANGES.md](docs/CHANGES.md), "Known limitations").

Ideas beyond the capstone
- Let the investigator re-check later when the re-test says "not yet confirmable", instead of stopping at the alert-time snapshot.
- A window-sensitivity study: shrink the prompt budget on dev to see how much headroom the 8,192-token window leaves.
- Test the same design with a larger window or another model, on dev only, to separate the effect of the model from the design.
- More causes and more incident families; a fix-suggestion step that is validated against a catalogue of actions.
- Feed human review decisions back into the retrieval corpus.

## Repository map

| Path | What |
|---|---|
| `src/rca/shop`, `simulator`, `telemetry` | the synthetic shop, its shoppers, the published telemetry and the operator that injects faults |
| `src/rca/detector` | CUSUM monitors over the funnel, with alarms, incidents and a per-incident event log |
| `src/rca/tools` | 13 read-only evidence tools with typed arguments (`spec/tools.toml`) |
| `src/rca/agent` | the checklist, signal labels, the re-test, model ranking and validation, historical hints, the report, follow-ups |
| `src/rca/llm` | the gateway: call budget, prompt limits, retries, call log |
| `src/rca/rag` | chunking, the hybrid (keyword and vector) index, hosted and local encoders |
| `src/rca/console`, `src/rca/ui` | the htmx console (8200) and the read-only Streamlit viewer (8501) |
| `src/rca/obs` | Langfuse tracing |
| `src/rca/harness` | the evaluation harness, scoring, taxonomy, guards |
| `src/rca/truth` | sealed truth of injected faults (the investigator packages never import it) |
| `spec/` | the specification: shop, causes, thresholds, tools, checklist, scoring policy |
| `corpus/` | incident records and reference documents for retrieval |
| `eval/`, `eval_b/` | the frozen gold sets, with manifests |
| `docs/` | the guide, change log, deviations, plans, reviews and result files |
| `LICENSE`, `THIRD_PARTY_NOTICES.md` | the MIT licence of the project's own code and documents; licences of the data and models it uses |
| `Dockerfile`, `docker-compose.yml`, `docker/` | the container deployment |
