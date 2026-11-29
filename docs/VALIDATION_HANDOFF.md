# Validation handoff: run the apps locally and check they work

For a person (or an agent) who wants to confirm that the three apps run and that each page shows what it should. About 20 minutes plus the
wait for one injected incident. No API keys are needed. Everything is simulated; nothing leaves your machine. This was run by the author on
Linux from a fresh clone on 29 Nov 2026 (the observations below come from that run); the Docker path was run on a Mac the same day.

## The three apps

| App | Address | What it is |
|---|---|---|
| **The shop** | http://127.0.0.1:8100/store (metrics: `/store/metrics`) | the simulated storefront and its live metrics; where faults are injected |
| **The investigator console** | http://127.0.0.1:8200/investigations | incidents and investigations in full: every tool result, the model's exchanges, review and retry controls |
| **The Streamlit viewer** | http://127.0.0.1:8501 | a read-only view with a "Start here" page that explains itself |

## 1. Start

Pick one path.

**A. Docker** (needs Docker Desktop running):

```bash
git clone -b evals_langfuse_submission https://github.com/vsihag-github/Capstone.git && cd Capstone
docker compose up --build -d        # first build takes 3 to 5 minutes
docker compose ps                   # shop, investigator, ui: healthy; init: exited (0)
```

**B. Without Docker** (needs Python 3.12 and `uv`):

```bash
git clone -b evals_langfuse_submission https://github.com/vsihag-github/Capstone.git && cd Capstone
uv sync && uv run rca setup-model && uv run rca build-catalog && uv run rca backfill
uv run rca start                    # leave this terminal running: shop 8100, investigator 8200
```

and in a second terminal, from the same folder, the viewer (port 8501 by default):

```bash
uv run --with streamlit streamlit run src/rca/ui/streamlit_app.py
```

## 2. Check each app with an empty shop

| Check | Expected |
|---|---|
| `curl -s http://127.0.0.1:8100/healthz` | `{"status":"ok","program":"world"}` |
| `curl -s http://127.0.0.1:8200/healthz` | `{"status":"ok","program":"investigator"}` |
| `curl -s http://127.0.0.1:8501/_stcore/health` | `ok` |
| Shop page `/store` | a product storefront loads (a few seconds on first load) |
| Shop page `/store/metrics` | live conversion metrics for the last minutes |
| Console `/investigations` | an empty list, no error |
| Viewer, **Start here** | "Investigator: answering", Incidents 0, Monitors 14, Investigations 0, "Detector running", and an info box "No incident yet". The sidebar has **Investigator console** and **The shop** links; both must open the real pages (they must **not** point at `http://investigator:8200`) |
| Viewer, **Incidents** | an info box "No incidents yet", no yellow warning |
| Viewer, **Monitors** | a table of 14 monitors with status "learning" at first |
| Viewer, **Investigations** | an info box "No investigation yet" |

## 3. Make an incident

```bash
uv run rca inject --list            # the scenarios: CL-01 ... CL-08
uv run rca inject CL-01             # "Ranker v42 over-weights popularity"; one injection at a time
```

(With Docker, run these from the cloned folder: the shop's port 8100 is published on your machine. If `uv` is not installed there, use
`docker compose exec shop rca inject CL-01`.) Then watch the pages. What happens, and when:

| When after injecting | What you should see (observed on 29 Nov unless marked) |
|---|---|
| Under a minute | **Incidents** shows one row: state `waiting`, title "Injected episode — awaiting detector alarm", no alert time. **Investigations** shows `INV-1` as `queued`, 0 tool calls. The viewer's *Start here* counts change to Incidents 1 and Investigations 1. |
| About 10 minutes (the alarm came at +10 minutes in my run) | the incident gets an **alert time**; the investigation starts within seconds, runs its checklist (**10 tool calls**, 10 evidence records) and moves to `awaiting_retest`. The viewer's Evidence panel lists the ten records (for example the change log showing a `ranker_config` change at the onset); the console says "Waiting for final post-trigger data" |
| About 10 minutes more (not observed in my run) | the re-test on fresh final data. Without model keys the investigator cannot rank causes: expect `awaiting_human_review` or `incomplete`, with the evidence and events kept. This is designed behaviour, not a failure |
| With model keys (not run here) | a ranking, then a report (`report_ready`) in the console and the viewer |

The viewer does not refresh by itself: reload the page (or switch pages) to see new rows. The console's **Investigations** page shows the
same records with every tool result and, once a model is involved, its exchanges.

To finish: `uv run rca inject --reset`, and wait five minutes before injecting another fault. `docker compose down -v` removes the Docker
containers and the synthetic data.

## What the pages look like

The viewer's Start page on an empty shop, then its Investigations page about 11 minutes after an injection (evidence panel open), then the
console's list at the same moment:

![Viewer, Start here](assets/screenshots/viewer-start-here.png)

![Viewer, Investigations with evidence](assets/screenshots/viewer-investigations-evidence.png)

![Console, Investigations](assets/screenshots/console-investigations.png)

## 4. If something is wrong

| Symptom | Meaning | What to do |
|---|---|---|
| Viewer shows a yellow box "did not answer /api/incidents ... 404" | the viewer is older than the investigator, or the investigator is an old version | update both from the same branch and rebuild (`docker compose up --build -d`) |
| Yellow box with a connection error | the investigator is not running, or `INVESTIGATOR_URL` is wrong | `docker compose ps` / is `rca start` still running? |
| Investigations page says "no investigator.db" | the viewer cannot see the data folder | Docker shares the `rca-data` volume automatically; without Docker set `RCA_DATA_DIR` to the same folder as `rca start` |
| A sidebar link opens a page that does not load | a wrong public address | set `INVESTIGATOR_PUBLIC_URL` and `SHOP_PUBLIC_URL` (defaults: 127.0.0.1:8200 and 8100) |
| `docker compose up` stops at "failed to list workers ... EOF" | Docker's engine is not running, not the project | start or restart Docker Desktop and retry |
| `inject` is refused with HTTP 409 | an injection is already active, or a reset was within five minutes | `rca inject --reset`, wait five minutes |
| Port 8100, 8200 or 8501 is in use | another copy is running | `docker compose down` in the other folder |

## 5. What to report back

Copy this and fill it in (a screenshot of each viewer page is ideal):

```text
Machine / OS:                      Path used: Docker / local
healthz shop / investigator / ui:  ok / ok / ok
Shop /store and /store/metrics:    load / do not load
Console /investigations:           loads / error
Viewer Start here (empty):         statuses shown, links open the right pages: yes / no
Viewer Incidents / Monitors / Investigations (empty): no warning: yes / no
After inject CL-01 (about 1 minute): Incidents shows 1 waiting row: yes / no; Investigations shows INV-1 queued: yes / no
After the alarm (optional, several minutes): the incident has an alert time: yes / no; tool calls about 10: yes / no
Anything unexpected (paste the exact text):
```
