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
reads the investigator's JSON routes (`/api/incidents`, `/api/monitors`) and opens `investigator.db` read-only; the sidebar shows which
investigator it talks to (`INVESTIGATOR_URL`; in Docker it is `http://investigator:8200`).

| Page | Empty shop (just started) | After an incident |
|---|---|---|
| **Incidents** | an empty table, no warning | one row per detector incident (state, title, opened, estimated onset, alert time); pick one to see its full record |
| **Monitors** | a table of the monitors and "Detector running" | the same, with the monitors in alarm |
| **Investigations** | "No investigation yet" | one row per investigation; pick one for its report, evidence and event list |

**To see it populated** (about 10 to 20 minutes, because the detector waits for final five-minute data):

```bash
uv run rca inject --list                  # the scenarios
uv run rca inject CL-01                   # injects a fault into the running shop (one at a time)
```

Then refresh the viewer every few minutes. The Incidents page fills when the detector alarms; the Investigations page fills when the
investigator queues it (within its 30-second poll), and shows evidence and a state. Without model keys the investigation collects
evidence but cannot rank causes. When you are done: `uv run rca inject --reset` (and wait five minutes before another injection). In
Docker the same commands work from the cloned folder, because the shop's port 8100 is published on the host.

**If you see a yellow warning instead of a table:** it names the URL it could not read. A "404" means the viewer is asking an investigator
that does not serve `/api/...` (an old version); a "connection" error means the investigator is not running or `INVESTIGATOR_URL` is wrong.
**If Investigations says "no investigator.db":** the viewer cannot see the data folder; with Docker it shares the `rca-data` volume, without
Docker set `RCA_DATA_DIR` to the same folder as `rca start`.
