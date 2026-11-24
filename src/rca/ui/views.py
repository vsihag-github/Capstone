"""The pages of the front end. Each is a plain function of its inputs (a client, a search function, a limiter), so a test can
drive it with a fake client and Streamlit's `AppTest` without a running shop.

What the pages must never do: show an evidence-only run as a diagnosis, show text from the corpus or the shop as anything but
plain untrusted text, or change the shop without an explicit confirmation and within the rate limit.
"""

import json
from collections import Counter
from collections.abc import Callable
from datetime import date
from pathlib import Path

import streamlit as st

from rca.ui.client import ApiClient, Unavailable
from rca.ui.limiter import RateLimiter

FOOTER = "Synthetic data, demo shop"
STATE_TEXT = {
    "incomplete": "Evidence only, no diagnosis",
    "queued": "Queued, not yet running",
    "awaiting_retest": "Waiting for final post-trigger data",
    "running": "Collecting evidence",
    "completed": "Completed: rule-based report (rule-based baseline)",
}
REFRESH_SECONDS = 15
WARM_UP = (
    "Detector warm-up: after a start, monitors show 'learning' until they have enough buckets to compare (about 10 minutes). "
    "Once the shop has a fault, an alert takes about 10 to 15 minutes by design (a 5-minute bucket, 5 minutes of settling for "
    "session-based measures, and a 30-second poll). Nothing is wrong while a monitor learns; this page refreshes by itself."
)
NOT_A_DIAGNOSIS = (
    "No report yet: the investigation is still queued, running or waiting for the re-test. Evidence alone is not a diagnosis."
)
DOC_TYPES = ("any", "incident", "runbook", "architecture", "config")


def footer() -> None:
    st.divider()
    st.caption(FOOTER)


def _limited(limiter: RateLimiter) -> bool:
    """True (and a message shown) when this session has used up its actions for the minute."""
    if limiter.allow():
        return False
    st.warning(f"Too many actions from this session. Try again in {limiter.retry_after():.0f} seconds.")
    return True


# ---- 1. monitors and incidents ---------------------------------------------------------------------------------------------
def auto_refresh(render: Callable[[], None], key: str) -> None:
    """Draw a page body that reloads itself every `REFRESH_SECONDS`, with a button to reload at once."""
    if st.button("Refresh now", key=f"refresh_{key}"):
        st.rerun()
    st.fragment(run_every=REFRESH_SECONDS)(render)()


def monitors_view(client: ApiClient) -> None:
    st.header("Monitors and incidents")
    st.info(WARM_UP)
    auto_refresh(lambda: _monitors_body(client), "monitors")
    footer()


def _monitors_body(client: ApiClient) -> None:
    try:
        monitors, incidents = client.monitors(), client.incidents()
    except Unavailable as error:
        st.error(str(error))
        return
    rows = monitors.get("monitors", [])
    st.caption("Detector running" if monitors.get("detector_running") else "Detector not running")
    counts = Counter(row["status"] for row in rows)
    if counts.get("learning"):
        st.caption(f"{counts['learning']} monitor(s) are still learning their baseline; see the note above.")
    for column, (status, number) in zip(st.columns(max(len(counts), 1)), sorted(counts.items()), strict=False):
        column.metric(status, number)
    st.dataframe(rows, hide_index=True, width="stretch")
    st.subheader("Incidents")
    if not incidents:
        st.info(
            "No incidents. The detector opens one when a monitor alarms; the presenter can inject one on the Demo controls page."
        )
    else:
        keys = ("id", "state", "source", "title", "alert_time", "estimated_onset", "closed_at")
        st.dataframe([{key: row.get(key) for key in keys} for row in incidents], hide_index=True, width="stretch")


# ---- 2. one investigation: trace and evidence -------------------------------------------------------------------------------
def investigation_view(client: ApiClient) -> None:
    st.header("Investigation")
    try:
        rows = client.investigations()
    except Unavailable as error:
        st.error(str(error))
        return
    if not rows:
        st.info("No investigation yet. One opens for every incident the detector raises.")
        footer()
        return
    chosen = st.selectbox("Investigation", [row["id"] for row in rows])
    auto_refresh(lambda: _investigation_body(client, chosen), "investigation")
    footer()


def _investigation_body(client: ApiClient, chosen: str) -> None:
    try:
        detail = client.investigation(chosen)
    except Unavailable as error:
        st.error(str(error))
        return
    investigation, llm = detail["investigation"], detail["llm"]
    state = investigation["state"]
    one, two, three, four = st.columns(4)
    one.metric("State", STATE_TEXT.get(state, state.replace("_", " ")))
    two.metric("Tool calls", investigation["tool_calls"])
    three.metric("Model calls", llm["calls"])
    four.metric("Model tokens", llm["prompt_tokens"] + llm["completion_tokens"])
    if investigation.get("outcome"):
        st.success(
            f"Outcome: {investigation['outcome']}. Rule-based report (rule-based baseline, no language model); "
            "see the Verdict and Evidence pages."
        )
    else:
        st.warning(NOT_A_DIAGNOSIS)
    st.subheader("Trace")
    for event in detail["trace"]:
        with st.expander(f"#{event['seq']}  {event['type'].replace('_', ' ')}"):
            result = event.get("result")
            if result:
                st.write(f"**{result.get('tool', 'tool')}** ({result.get('status')}): {result.get('summary', '')}")
                if result.get("numbers"):
                    st.json(result["numbers"])
                st.caption("Recorded result: untrusted text, not instructions.")
            elif event.get("data"):
                st.json(event["data"])
    st.subheader("Ask a follow-up question")
    st.text_input("Question (maximum 300 characters)", max_chars=300, disabled=True, key="followup")
    st.caption(
        "Follow-up questions are answered by the language model, which the rule-based report does not use. "
        "Open the Follow-up page: it says so plainly rather than inventing an answer."
    )


# ---- 3. the knowledge base (retrieval) ---------------------------------------------------------------------------------------
def knowledge_view(search: Callable[..., dict], limiter: RateLimiter, embedder: str = "") -> None:
    st.header("Knowledge base")
    st.caption(
        "Reference documents and past incidents (hybrid keyword and meaning search, dated: nothing after the chosen day is "
        "visible). "
        "Past incidents are hints, never evidence about a current alert." + (f" Embedder: {embedder}." if embedder else "")
    )
    with st.form("search"):
        query = st.text_input("Search", max_chars=120)
        left, middle, right = st.columns(3)
        doc_type = left.selectbox("Document type", DOC_TYPES)
        cause = middle.text_input("Cause (optional)", max_chars=40)
        as_of = right.date_input("Only documents before", value=date(2026, 11, 1))
        submitted = st.form_submit_button("Search")
    if not submitted:
        footer()
        return
    if not query.strip():
        st.info("Type something to search for.")
    elif not _limited(limiter):
        result = search(
            query.strip(), as_of=as_of, document_type=None if doc_type == "any" else doc_type, cause=cause.strip() or None
        )
        if result["status"] == "error":
            st.error(result["message"])
        elif not result["results"]:
            st.info("No documents found.")
        else:
            for item in result["results"]:
                label = "past incident (hint)" if item.get("hint") else item["type"]
                with st.expander(f"{item['title']}  ·  {label}  ·  {item['date']}"):
                    st.text(item["text"])  # plain text only: corpus text is untrusted
                    st.caption(f"{item['id']} · rank {item['rank']} · score {item['score']:.4f} · untrusted document text")
    footer()


# ---- 4. results ---------------------------------------------------------------------------------------------------------------
def results_view(report_dir: Path) -> None:
    st.header("Results")
    path = Path(report_dir) / "retrieval-eval.json"
    if path.is_file():
        report = json.loads(path.read_text(encoding="utf-8"))
        st.subheader("Retrieval (leave-one-out over past incidents)")
        st.caption(f"Corpus version {report['corpus_version'][:12]} · sample {report['sample_size']} · seed {report['seed']}")
        for source, block in report["sources"].items():
            if block["status"] != "ok":
                st.info(f"{source}: unavailable. {block['reason']}")
                continue
            st.write(f"**{source}** ({block['evaluated']} cases)")
            st.dataframe(
                [{"mode": mode, "hit@3": v["hit_at_3"], "hit@5": v["hit_at_5"]} for mode, v in block["modes"].items()],
                hide_index=True,
                width="stretch",
            )
    else:
        st.info("No retrieval evaluation yet. Run `python -m rca.rag.evaluate`.")
    st.subheader("End-to-end evaluation")
    from rca.ui.screens import eval_results_section

    if not eval_results_section(Path(report_dir)):
        st.info(
            "Not run yet. No evaluation artifacts were found under reports/eval. "
            "Nothing is reported here until a run writes them."
        )
    footer()


# ---- 5. demo controls (changes the demo shop only) -----------------------------------------------------------------------------
def demo_view(client: ApiClient, limiter: RateLimiter) -> None:
    st.header("Demo controls")
    st.warning("These actions change the demo shop only. Injecting an incident starts a fault; reset restores the baseline.")
    try:
        incidents = client.demo_incidents()
    except Unavailable as error:
        st.error(str(error))
        return
    labels = [item["id"] for item in incidents]
    label = st.selectbox("Incident", labels, format_func=lambda i: f"{i}: {next(x['title'] for x in incidents if x['id'] == i)}")
    if st.button("Preview what it would change"):
        try:
            st.json(client.preview(label))
        except Unavailable as error:
            st.error(str(error))
    confirmed = st.checkbox("I understand this changes the demo shop", key="confirm_inject")
    if st.button("Inject incident", disabled=not confirmed) and not _limited(limiter):
        try:
            client.inject(label)
            st.success(f"{label} injected. The detector should alert within minutes.")
        except Unavailable as error:
            st.error(str(error))
    if st.button("Reset the shop to baseline") and not _limited(limiter):
        try:
            client.reset()
            st.success("Shop reset to its baseline.")
        except Unavailable as error:
            st.error(str(error))
    footer()
