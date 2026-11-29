# Deployment: Docker Compose

Added on 28 Nov 2026, adapted from `deepak-m1shra/agentic-ai-capstone` (`feature/upgrad-endpoints` at `4ce7355`), where the
same layout ran healthy on a Mac on 26 Nov. **Run on the Mac on 28 Nov:** the first run failed (the package was not found under `/app`), which an editable install fixed ([CHANGES.md](CHANGES.md)
entry 7); after that `init` exited 0, the shop was healthy and the investigator answered `/healthz`. The `ui` service (Streamlit, 8501)
was added afterwards. **On 29 Nov** a fresh clone of the pull-request branch was built on a Mac (a separate folder, no keys): `init` exited 0
and `shop`, `investigator` and `ui` all reported healthy in `docker compose ps`.

## What runs

| Service | Command | Port (host) | Health |
|---|---|---|---|
| `init` (one-shot) | `docker/init.sh`: `rca build-catalog`, seven days of synthetic history, optionally the corpus index | none | exits 0 |
| `shop` | `uvicorn rca.shop.app:app` | `127.0.0.1:8100` | `http://127.0.0.1:8100/healthz` |
| `investigator` | `uvicorn rca.console.app:app` (detector, investigations, console UI) | `127.0.0.1:8200` | `http://127.0.0.1:8200/healthz` |
| `ui` | `streamlit run src/rca/ui/streamlit_app.py` (viewer that never writes: its code opens the database read-only; the data volume is writable because SQLite's WAL mode needs it) | `127.0.0.1:8501` | `http://127.0.0.1:8501/_stcore/health` |

These are the two programs `rca start` launches (`src/rca/launcher.py`). They share the `rca-data` volume (SQLite).
One image, non-root user `rca` (uid 10001), read-only root filesystem, all capabilities dropped, no secret in the image:
keys come only from `.env` (copy `.env.example`). The htmx console on 8200 is the full UI (approvals, review, retry); the Streamlit viewer on 8501 only reads.

## Check on the Mac (about 10 minutes the first time: image build 3-5 min, history backfill several minutes)

```bash
cp .env.example .env            # fill LLM_* and LANGFUSE_* for live ranking and traces; empty keys still start the apps
docker compose up --build -d
docker compose ps               # shop and investigator: "healthy"; init: "exited (0)"
curl -fsS http://127.0.0.1:8100/healthz && curl -fsS http://127.0.0.1:8200/healthz
open http://127.0.0.1:8200/investigations
docker compose down             # keeps the volume; `docker compose down -v` deletes the synthetic data
```

For the live endpoint, mount the certificate (`./data/certs:/certs:ro`, `LLM_CA_CERT=/certs/vm04-ca.crt` and `EMBEDDINGS_CA_CERT=/certs/vm02-ca.crt`); for retrieval, run
`uv run rca setup-model` on the host, mount `./models:/app/models:ro` and set `INIT_BUILD_CORPUS=1` (both commented in
`docker-compose.yml`). The image installs the versions pinned in `uv.lock` from public PyPI, plus `langfuse==5.2.0`.

## Using the Streamlit viewer (what to click, what you should see)

The viewer (http://127.0.0.1:8501 with Docker; `uv run --with streamlit streamlit run src/rca/ui/streamlit_app.py` without) is read-only. It
opens on a **Start here** page that explains the project, shows whether the investigator is answering (counts of incidents, monitors and
investigations), describes each page and tells you how to make an incident. The sidebar has browser links to the investigator console and
the shop (the viewer itself reads the investigator at `INVESTIGATOR_URL`, which inside Docker is a private name; the links use
`INVESTIGATOR_PUBLIC_URL` and `SHOP_PUBLIC_URL`, default `127.0.0.1:8200` and `:8100`).

On an empty shop the three data pages show a plain "nothing yet" message, not an error. After `uv run rca inject CL-01` an incident (state
`waiting`) and a queued investigation appear within a minute; the detector's alarm and the ten tool calls follow after about ten minutes.
The full step-by-step check, with the timeline, screenshots, what to do when something is wrong and a form to report back, is in
[VALIDATION_HANDOFF.md](VALIDATION_HANDOFF.md).
