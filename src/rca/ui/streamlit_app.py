"""Streamlit front end (read-only): incidents, monitors and investigations of the running investigator.

    uv run streamlit run src/rca/ui/streamlit_app.py

It reads the investigator's JSON routes (incidents, monitors) and opens the investigation database read-only. It never writes,
never calls the shop's operator routes and holds no key. The full console (approvals, retry, review) stays the FastAPI/htmx
page on the investigator port. Settings: INVESTIGATOR_URL (default http://127.0.0.1:8200) and RCA_DATA_DIR (default ./data).
"""

import json
import os
import sqlite3
from pathlib import Path

import httpx
import streamlit as st

URL = os.environ.get("INVESTIGATOR_URL", "http://127.0.0.1:8200")
INCIDENTS_PATH, MONITORS_PATH = "/api/incidents", "/api/monitors"  # the investigator mounts its JSON routes under /api
DATA = Path(os.environ.get("RCA_DATA_DIR", "./data"))


def fetch(path: str):
    """GET a JSON route of the investigator; None (and a message) when it is not reachable."""
    try:
        response = httpx.get(f"{URL}{path}", timeout=5)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as error:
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


def incidents_page() -> None:
    st.subheader("Incidents")
    rows = fetch(INCIDENTS_PATH)
    if rows is None:
        return
    st.dataframe([{k: r.get(k) for k in ("id", "state", "title", "opened_at", "estimated_onset", "alert_time", "closed_at")}
                  for r in rows], width="stretch")
    if rows:
        chosen = st.selectbox("Incident", [r["id"] for r in rows])
        st.json(next(r for r in rows if r["id"] == chosen))


def monitors_page() -> None:
    st.subheader("Monitors")
    data = fetch(MONITORS_PATH)
    if data is None:
        return
    st.caption("Detector running" if data.get("detector_running") else "Detector not running")
    st.dataframe(data.get("monitors", []), width="stretch")


def investigations_page() -> None:
    st.subheader("Investigations")
    rows = query("SELECT id, incident_id, state, started_at, outcome, model_calls, tool_calls FROM investigations "
                 "ORDER BY started_at DESC, id DESC")
    if not rows:
        st.info("No investigation yet (or no investigator.db under " + str(DATA) + ").")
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
        st.info("No report: the investigation did not reach one (see the events).")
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
    st.caption("Read-only view. All shop data is synthetic. Approvals and review stay in the investigator console.")
    pages = {"Incidents": incidents_page, "Monitors": monitors_page, "Investigations": investigations_page}
    pages[st.sidebar.radio("Page", list(pages))]()
    st.sidebar.caption(f"Investigator: {URL}")


main()
