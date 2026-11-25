# Deployment with Docker Compose

Status: **run once on a developer Mac on 26 Nov 2026** (`docker compose up --build` from the repository folder, image `rca-investigator:local`, built from the code of that day, the live path included): `docker compose ps` showed `shop`, `investigator` and `ui` as `Up (healthy)` on `127.0.0.1:8100`, `8200` and `8501`; `curl localhost:8100/healthz` answered `{"status":"ok","program":"world"}`, `localhost:8200/healthz` answered `{"status":"ok","program":"investigator"}` and the UI answered HTTP 200. **Not run:** `tools/clean_machine_test.sh` and the GitHub CI workflow. The rest of this page was written earlier, in a sandbox with the Docker client but **no Docker
daemon** (nothing was built there). The sandbox this page was written in has the Docker client (Docker 29.10.0, Compose 5.7.1) but **no Docker
daemon**, so **nothing was built and no container was started**. What *was* done, by running it on 22 Nov 2026:

| Check | Result |
|---|---|
| `docker compose config -q` on `docker-compose.yml` | passes (the file is valid and every `${...}` resolves) |
| `docker compose config --services` | `init`, `shop`, `investigator`, `ui` |
| `sh -n docker/init.sh` | no syntax error |
| Every path the `Dockerfile` copies (`pyproject.toml`, `uv.lock`, `README.md`, `.python-version`, `src`, `spec`, `corpus`, `docker/init.sh`) | exists, and `.dockerignore` does not exclude it |
| The commands the containers run (`rca.shop.app:app`, `rca.console.app:app`, `python -m rca.ui`) | the modules import in a clean uv environment |
| The init step's commands (`rca build-catalog`, the history backfill, `rca build-corpus`) | each was run on its own outside Docker (`docs/INSTALLATION.md`, sections 5 and 6) |
| `tests/unit/test_docker_files.py` | part of the unit suite, which passed |

What is **not** verified: that the image builds, that the containers start and become healthy, the health checks, the volume, the upgrade
and backup commands below, and the continuous-integration workflow (`.github/workflows/ci.yml`, never run on GitHub). Treat every command
here as the intended procedure and report what really happens. All data is synthetic.

## 1. What the compose file starts

One image (`rca-investigator:local`, built from `Dockerfile`) is used for four services; the `command` decides the role.

| Service | Command | Port (published on `127.0.0.1` only) | Waits for | Health check |
|---|---|---|---|---|
| `init` | `rca-init` (runs `docker/init.sh`, then exits) | none | nothing | none (`restart: "no"`; others wait for it to finish successfully) |
| `shop` | `uvicorn rca.shop.app:app` on 8100 | `127.0.0.1:8100` | `init` completed | `curl -fsS http://127.0.0.1:8100/healthz` every 10 s, 12 retries, 20 s start period |
| `investigator` | `uvicorn rca.console.app:app` on 8200 | `127.0.0.1:8200` | `shop` healthy | the same on 8200 |
| `ui` | `python -m rca.ui` (Streamlit) | `127.0.0.1:8501` | `investigator` healthy | `curl -fsS http://127.0.0.1:8501/_stcore/health` |

Start order is therefore `init`, then `shop`, `investigator`, `ui`. Inside the compose network the programs find each other by service name
(`RCA_WORLD_URL=http://shop:8100`, `RCA_INVESTIGATOR_URL=http://investigator:8200`).

**The init step** (`docker/init.sh`) prepares the shared data volume and is safe to run again (it skips finished work):

1. builds `catalog.db` if it is missing (`rca build-catalog`; 8.5 s on 4 cores, measured outside Docker);
2. creates seven days of history if needed (`backfill.run_if_needed`; 17 s measured outside Docker);
3. only if `INIT_BUILD_CORPUS=1` and `corpus.db` is missing: `rca build-corpus --allow-incomplete`.

The retrieval index is **not** built by default. Without it the knowledge-base page has nothing to search and the investigator's text
checks are limited. Set `INIT_BUILD_CORPUS=1` in `.env` to build it (it needs hosted embeddings, or the local model: section 4).

**Volumes.** One named volume, `rca-data`, mounted at `/app/data` in all four services (the Compose project name is the folder name, so the
volume is called `agentic-ai-capstone_rca-data`, as `docker compose config` shows). It holds `catalog.db`, `telemetry.db`, `world.db`,
`truth.db`, `investigator.db`, `corpus.db` and `logs/`. Nothing else is writable: the root file system is read-only, `/tmp` is a tmpfs, and
`HOME=/tmp`.

**Hardening already in the file** (checked by `tests/unit/test_docker_files.py`): non-root user (uid 10001), `read_only: true`,
`cap_drop: [ALL]`, `no-new-privileges`, ports bound to `127.0.0.1`, no secret in the file or the image.

## 2. First start

Needs Docker with a recent Compose (the file uses the optional `env_file: path: .env, required: false` form, which arrived in Compose 2.24; the sandbox had 5.7.1) and network access to PyPI at build time.

```bash
cp .env.example .env
```

(Optional: it can be skipped to run without the hosted endpoints. `required: false` means compose starts without a `.env`.)

```bash
docker compose up --build
```

Expected (intended, not run): the image builds (`uv sync --locked`, packages from PyPI), `init` prints `init done` and exits 0, then the
three programs become healthy. Open http://127.0.0.1:8501. To run in the background, add `-d`, then:

```bash
docker compose ps
```

Each of `shop`, `investigator` and `ui` should show `healthy`; `init` shows `exited (0)`. Logs:

```bash
docker compose logs -f investigator
```

## 3. Secrets: environment only, never in the image

Rules, and where each is enforced:

- Keys are read **at run time** from the container's environment. The compose file lists only non-secret settings under `environment:`;
  keys arrive through `env_file: .env`. The `Dockerfile` has no `ENV`/`ARG` for a key, and `.dockerignore` excludes `.env`, `.env.*`, `data`
  and `models`, so none of them can enter the image (`tests/unit/test_docker_files.py`).
- `.env` is git-ignored. Never commit it, never paste it in a chat, a ticket or a screenshot.
- **Do not paste the output of a plain `docker compose config`.** Run with a scratch `.env` containing a fake key, it printed that key in
  the `environment:` block of every service (verified on 22 Nov 2026). Use `docker compose config -q` (silent, what CI and
  `tools/clean_machine_test.sh` use) or `--no-env-resolution`. In general `docker inspect` also shows a container's environment, so treat
  the machine's Docker access as access to the keys.
- Certificates are files, not variables. Put them in `data/certs/` on the host, uncomment the mount in `docker-compose.yml`
  (`- ./data/certs:/certs:ro` under `volumes:` of `x-rca`) and **change the paths in `.env`** to the container's view:

```text
LLM_CA_CERT=/certs/vm04-ca.crt
EMBEDDINGS_CA_CERT=/certs/vm02-ca.crt
```

  The template's `./data/certs/...` paths are right on the host and wrong inside the container: the symptom is a "certificate file not
  found" error at the first call. TLS verification stays on, always.
- Check the file before you start (names and verdicts only, never values): `uv run python tools/check_env.py --env .env --require chat`
  (`docs/CONFIGURATION.md`). It cannot know the container paths, so it will report the `/certs/...` files as missing on the host; that is
  expected for this check.

## 4. Hosted endpoints, or the local embedder

| Setup | `.env` | Needs | Notes |
|---|---|---|---|
| No model at all (default) | nothing | nothing | The programs run; the investigator shows "No AI explanation available". The corpus can still be built with the local encoder (below). |
| Hosted chat and embeddings (the graded setup) | `LLM_*` and `EMBEDDINGS_*`, the two certificate paths, `RCA_EMBEDDER=auto` (or `remote`) | the certificates mounted; the container must reach `103.42.50.41:1034` and `:1035` | A raw IP and non-443 ports are blocked by many firewalls and sandboxes. If the container cannot reach them, the symptom is a timeout, not a 401 (`docs/OFFICE_NETWORK.md`). |
| Local embedder | `RCA_EMBEDDER=local` | `models/` on the host, mounted | **The image has no models** (`models/` is in `.dockerignore`; the image only creates an empty `/app/models`). |

To use the local embedder (and the exact Qwen3 token counter) in Docker, fetch the models on the host once, then mount them read-only. The
code looks for `models/` relative to `/app`:

```bash
uv run rca setup-model
```

Add under `volumes:` of `x-rca` in `docker-compose.yml`: `- ./models:/app/models:ro`. Without the Qwen tokenizer the token guard falls back
to a safe over-count (`docs/review/ENDPOINT_CHECK.md`), so prompts are trimmed earlier than necessary but never sent too large. Both mounts are
the intended procedure and were not run.

Then build the index with the init step: put `INIT_BUILD_CORPUS=1` in `.env` and run `docker compose up --build` on a fresh volume, or build it
in the running stack:

```bash
docker compose run --rm init sh -c 'rca build-corpus --allow-incomplete'
```

Restart the investigator afterwards (`docker compose restart investigator`) so it opens the new index.

## 5. Rate limiting and caching

None of these is an environment variable or a compose setting today (`docs/CONFIGURATION.md`, section 3):

| Knob | Where it lives |
|---|---|
| Streamlit front end: 20 actions a minute per browser session | `src/rca/ui/app.py` |
| Chat model: one request at a time per process, 429 retried after 2, 4, 8 s | `src/rca/llm/gateway.py` |
| Response cache and replay | `src/rca/llm/cache.py`; no program enables it yet, the evaluation harness does |

Because the upGrad key allows **one active request across the whole team**, do not run two stacks (or a stack and an evaluation) with the same
key at the same time.

## 6. Data, backup and restore

Everything stateful is in the `rca-data` volume. SQLite databases write a journal (`telemetry.db-wal`), so **stop the writers before copying**.
Intended commands (not run); the volume name is `agentic-ai-capstone_rca-data` unless you changed the folder name:

```bash
docker compose stop
```

```bash
docker run --rm -v agentic-ai-capstone_rca-data:/data -v "$PWD":/backup python:3.12-slim tar czf /backup/rca-data-backup.tgz -C /data .
```

```bash
docker compose start
```

Restore into an empty volume (after `docker compose down -v`, which deletes the data):

```bash
docker run --rm -v agentic-ai-capstone_rca-data:/data -v "$PWD":/backup python:3.12-slim tar xzf /backup/rca-data-backup.tgz -C /data
```

Facts that follow from the code, not from a Docker run:

- The data is **synthetic and regenerable**: a lost volume is rebuilt by the init step in about half a minute (catalog, then history). A
  backup matters only for what you want to keep: the investigation records, the audit log and the corpus index.
- The history is generated up to the moment of the build. If the stack is stopped for days, the telemetry has a gap; the detector marks
  those buckets unknown and does not invent traffic (`README.md`). For a clean demo, recreate the volume.
- The sealed truth (`truth.db`) lives in the same volume. Do not share a backup with anyone who must not see the held-out truth.

## 7. Upgrade

```bash
git pull
```

```bash
docker compose build
```

```bash
docker compose up -d
```

`init` runs again and skips finished work. If a release changes the data layout, delete the volume and let `init` rebuild it (section 6 first,
if you need the old records). Rebuild without the layer cache after a lock-file change you doubt: `docker compose build --no-cache`.
The base image `python:3.12-slim` and `pip install uv` are **not pinned** (no digest, no version), so two builds on different days can differ
slightly; the Python packages themselves are pinned by `uv.lock` (`uv sync --locked`).

## 8. Stop and clean

| Goal | Command | Effect |
|---|---|---|
| Stop, keep data | `docker compose stop` | containers stay, volume stays |
| Remove containers, keep data | `docker compose down` | volume stays |
| Remove containers and **delete the data** | `docker compose down -v` | the next start rebuilds the data |
| Remove the image | `docker image rm rca-investigator:local` | the next `up` rebuilds |
| See disk used | `docker system df` | |

## 9. The clean-machine test script

`tools/clean_machine_test.sh [branch]` clones the branch into a temporary folder, installs from the lock file only (`uv sync --locked --group ui`),
runs `ruff`, `rca spec-check`, the corpus audit and the unit tests, then **if a Docker daemon answers** validates the compose file
(`docker compose config -q`) and builds the image; otherwise it prints "docker not available here: skipped compose build" and still
reports `CLEAN MACHINE CHECK PASSED` for the Python part. It uses no keys and reads no `.env`. CLEAN_MACHINE_RESULT_PLACEHOLDER

## 10. Troubleshooting

All rows are from reading the files and the project's history, not from a Docker run, except where noted.

| Symptom | Likely cause | Fix |
|---|---|---|
| `failed to connect to the docker API at unix:///var/run/docker.sock` (seen in this sandbox) | no Docker daemon running | start Docker Desktop or the service; the CLI alone cannot build |
| `env_file ... .env: no such file` or an unknown `required` key | Compose older than 2.24 | upgrade Compose, or create an empty `.env` and remove `required: false` |
| `shop` never becomes healthy | `init` failed (it must exit 0), or the volume holds a half-built catalog | `docker compose logs init`; remove the volume and start again |
| `investigator` unhealthy while `shop` is fine | the investigator needs the shop's data folder; a different volume or `RCA_DATA_DIR` | all four services must mount `rca-data` at `/app/data` |
| The UI shows "not available" boxes | a program is down, or the investigator does not serve a route the UI expects yet | `docs/API.md`, section "Routes the Streamlit front end calls that the investigator does not serve yet" |
| "certificate file not found" at the first model call | host paths (`./data/certs/...`) left in `.env`, or the mount is still commented out | section 3 |
| Timeout (not 401) calling the endpoints | the raw IP and ports are blocked from this network | another network or a hotspot (`docs/OFFICE_NETWORK.md`) |
| `Cannot start: already in use: port 8100` (seen when running without Docker) | a local `rca start` holds the port | stop it, or change the published port in the compose file |
| Build fails at `uv sync --locked` with a certificate error | the company network inspects HTTPS during the build | build on another network, or add the company CA to the build (not covered here) |
| `uv.lock needs to be updated` at build | `pyproject.toml` changed without `uv lock` | run `uv lock` on the host and commit it |
| Operator and admin routes are reachable from other containers | by design: the front end's demo controls (and, once wired, the remediation executor) call the shop's operator and admin routes, and those routes have no login; only the **host** ports are loopback-only | do not attach other containers to this network |
