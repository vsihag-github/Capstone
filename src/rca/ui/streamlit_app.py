"""Streamlit front end (read-only): a guide, the incidents, monitors and investigations of the running investigator.

    uv run --with streamlit streamlit run src/rca/ui/streamlit_app.py

It reads the investigator's JSON routes (`/api/incidents`, `/api/monitors`) and opens the investigation database read-only.
It never writes, never calls the shop's operator routes and holds no key. The full console (approvals, retry, review) stays the
FastAPI/htmx page on the investigator port. Settings:

* INVESTIGATOR_URL: where this program reads the investigator (default http://127.0.0.1:8200; inside Docker it is the private name
  http://investigator:8200, which a browser cannot open);
* INVESTIGATOR_PUBLIC_URL and SHOP_PUBLIC_URL: the addresses to show as links for a person's browser (defaults 127.0.0.1:8200 and
  127.0.0.1:8100, which are the published ports both with and without Docker);
* RCA_DATA_DIR: the folder holding investigator.db (default ./data).
"""

import json
import os
import sqlite3
from pathlib import Path

import httpx
import streamlit as st

URL = os.environ.get("INVESTIGATOR_URL", "http://127.0.0.1:8200")
PUBLIC_URL = os.environ.get("INVESTIGATOR_PUBLIC_URL", "http://127.0.0.1:8200").rstrip("/")
SHOP_URL = os.environ.get("SHOP_PUBLIC_URL", "http://127.0.0.1:8100").rstrip("/")
DATA = Path(os.environ.get("RCA_DATA_DIR", "./data"))
INCIDENTS_PATH, MONITORS_PATH = "/api/incidents", "/api/monitors"  # the investigator mounts its JSON routes under /api
PAGES = ("Start here", "Incidents", "Monitors", "Investigations")


def fetch(path: str, *, quiet: bool = False):
    """GET a JSON route of the investigator; None (and a warning unless quiet) when it is not reachable."""
    try:
        response = httpx.get(f"{URL}{path}", timeout=5)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as error:
        if not quiet:
            st.warning(f"The investigator at {URL} did not answer {path}: {error}")
        return None


def query(sql: str, args: tuple = ()) -> list[dict]:
    """A read-only query on investigator.db; empty when the file does not exist yet."""
    path = DATA / "investigator.db"
    if not path.is_file():
        return []
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute(sql, args)]


def start_page() -> None:
    st.subheader("Start here")
    st.markdown(
        "This is a **read-only view** of an investigator for a simulated online shop. When the shop's conversion rate "
        "drops, a detector "
        "raises an **incident**, the investigator collects evidence with read-only tools, re-tests the drop on fresh "
        "data, asks a small "
        "language model to rank the likely causes, and **code checks every claim** before a report is saved. A drop is "
        "not a cause: "
        "the report is a *hypothesis*, or *inconclusive* when the evidence is thin. All shop data is simulated."
    )
    st.markdown("**Is it working?**")
    incidents = fetch(INCIDENTS_PATH, quiet=True)
    monitors = fetch(MONITORS_PATH, quiet=True)
    if incidents is None or monitors is None:
        st.warning(
            f"This viewer cannot reach the investigator at {URL}. Start it (`docker compose up -d`, or `uv run rca "
            f"start`) and reload. "
            "In Docker this name only exists inside the containers; a browser should use the links in the sidebar."
        )
    else:
        investigations = query("SELECT id FROM investigations")
        columns = st.columns(4)
        columns[0].metric("Investigator", "answering")
        columns[1].metric("Incidents", len(incidents))
        columns[2].metric("Monitors", len(monitors.get("monitors", [])))
        columns[3].metric("Investigations", len(investigations))
        st.caption("Detector running" if monitors.get("detector_running") else "The detector is not running.")
        if not incidents:
            st.info(
                "No incident yet: the shop is healthy, or no fault has been injected. Open **Nothing here yet?** below "
                "to make one."
            )
    st.markdown("**What each page shows**")
    st.markdown(
        "| Page | What you see |\n|---|---|\n"
        "| **Incidents** | one row per detector incident: its state, when it opened, the estimated onset and the alert time. |\n"
        "| **Monitors** | the detector's monitors (the whole shop, each device, category and query type, the checkout stage). |\n"
        "| **Investigations** | one row per investigation; pick one for its report, its evidence records and the list "
        "of stored events. |"
    )
    with st.expander("Nothing here yet? Make an incident (10 to 20 minutes)"):
        st.markdown(
            "The detector waits for *final* five-minute data, so an alarm arrives some minutes after a fault starts. "
            "In a terminal, from the "
            "repository folder:\n\n"
            "```bash\nuv run rca inject --list      # the scenarios\nuv run rca inject CL-01       # inject one fault "
            "(one at a time)\n```\n\n"
            "Then reload this page every few minutes: **Incidents** fills when the detector alarms, **Investigations** "
            "shortly after. "
            "Without model keys the investigator collects evidence but cannot rank causes. Finish with `uv run rca "
            "inject --reset` and wait five "
            "minutes before the next one."
        )
    with st.expander("Words you will see"):
        st.markdown(
            "* **Incident states:** `waiting` (alarm raised, investigation not started), `investigating`, `reported`, `closed`.\n"
            "* **Investigation states:** `queued`, `running`, `awaiting_retest` (waiting for fresh data), "
            "`awaiting_human_review` (the model's "
            "ranking failed the code's checks, or no model is configured), `report_ready`, `incomplete`, `interrupted`.\n"
            "* **Re-test:** the check on fresh final data that the drop is still there (`confirmed`, `recovered`, `not "
            "yet confirmable`).\n"
            "* **Hypothesis / inconclusive:** a ranked guess that passed the checks, versus an honest 'cannot tell'. "
            "Neither is a verified diagnosis.\n"
            "* **Evidence record:** the stored output of one tool call, with an id such as `INV-1:E3`."
        )


def incidents_page() -> None:
    st.subheader("Incidents")
    st.caption("One row per incident the detector raised. Newest first. Pick one below the table for its full record.")
    rows = fetch(INCIDENTS_PATH)
    if rows is None:
        return
    if not rows:
        st.info("No incidents yet. The shop is healthy, or no fault has been injected: see **Start here** for how to make one.")
        return
    st.dataframe([{k: r.get(k) for k in ("id", "state", "title", "opened_at", "estimated_onset", "alert_time", "closed_at")}
                  for r in rows], width="stretch")
    chosen = st.selectbox("Incident", [r["id"] for r in rows])
    st.json(next(r for r in rows if r["id"] == chosen))


def monitors_page() -> None:
    st.subheader("Monitors")
    st.caption("The detector's monitors. A monitor in alarm has seen the conversion rate fall on final data.")
    data = fetch(MONITORS_PATH)
    if data is None:
        return
    st.caption("Detector running" if data.get("detector_running") else "The detector is not running.")
    st.dataframe(data.get("monitors", []), width="stretch")


def investigations_page() -> None:
    st.subheader("Investigations")
    st.caption("One row per investigation, newest first: the evidence collection, the re-test and the ranking for one incident.")
    rows = query("SELECT id, incident_id, state, started_at, outcome, model_calls, tool_calls FROM investigations "
                 "ORDER BY started_at DESC, id DESC")
    if not rows:
        st.info(
            "No investigation yet (or no investigator.db under " + str(DATA) + "). It appears after an incident is "
            "raised: see **Start here**."
        )
        return
    st.dataframe(rows, width="stretch")
    chosen = st.selectbox("Investigation", [r["id"] for r in rows])
    row = query("SELECT * FROM investigations WHERE id=?", (chosen,))[0]
    st.write(f"State: **{row['state']}**. Model calls: {row['model_calls']} (limit 10). Tool calls: {row['tool_calls']}.")
    report = json.loads(row["report"]) if row["report"] else None
    if report:
        st.markdown("**Report** (a hypothesis, not a verified diagnosis)" if report.get("validated") is False else "**Report**")
        st.json(report)
    else:
        if row["state"] in ("queued", "running", "awaiting_retest"):
            st.info(
                f"No report yet: this investigation is {row['state']}. "
                "A report is saved after the re-test and, for a confirmed drop, a validated ranking."
            )
        else:
            st.info(f"No report: the investigation ended as {row['state']} without one (see the events).")
    with st.expander("Evidence"):
        for item in query("SELECT id, record FROM evidence WHERE investigation_id=? ORDER BY sequence", (chosen,)):
            record = json.loads(item["record"])
            st.markdown(f"`{item['id']}`: {record.get('tool')} ({record.get('status')}): {record.get('summary')}")
    with st.expander("Events"):
        events = query("SELECT seq, time, type FROM investigation_events WHERE scope='investigation' AND scope_id=? ORDER BY seq",
                       (chosen,))
        st.dataframe(events, width="stretch")


def main() -> None:
    st.set_page_config(page_title="RCA investigator", layout="wide")
    st.title("Autonomous RCA Investigator")
    st.caption("Read-only view. All shop data is simulated. Approvals and review are in the investigator console.")
    pages = {"Start here": start_page, "Incidents": incidents_page, "Monitors": monitors_page,
             "Investigations": investigations_page}
    pages[st.sidebar.radio("Page", PAGES)]()
    st.sidebar.markdown(
        "**Open in your browser**\n\n"
        f"* [Investigator console]({PUBLIC_URL}/investigations) (reviews, retries)\n"
        f"* [The shop]({SHOP_URL}/store) and its [live metrics]({SHOP_URL}/store/metrics)"
    )
    with st.sidebar.expander("How this viewer connects"):
        st.write(f"It reads the investigator at `{URL}`. Inside Docker that is a private name; use the links above in a browser.")


main()
