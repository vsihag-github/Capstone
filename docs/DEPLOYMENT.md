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
| `ui` | `streamlit run src/rca/ui/streamlit_app.py` (read-only viewer; data volume mounted read-only) | `127.0.0.1:8501` | `http://127.0.0.1:8501/_stcore/health` |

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
