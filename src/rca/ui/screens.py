"""Screens for a finished investigation: start, verdict, evidence, follow-up, approval and undo, replay, evaluation results.

Rules every screen keeps: a result is shown as a verdict only when the report is `validated` (code said so); text that came from
the shop, tickets or the model is shown as plain text after a PII and secret scrub; numbers are shown as given, never computed
here; nothing changes the shop except the approval screen, which needs a typed phrase and is rate limited.
"""

import json
from pathlib import Path

import streamlit as st

from rca.safety import pii, refusal, secrets
from rca.ui.client import ApiClient, Unavailable
from rca.ui.limiter import RateLimiter
from rca.ui.report import Report
from rca.ui.views import STATE_TEXT, _limited, footer

NOT_VALIDATED = "This report has not passed the citation check. It is shown for inspection only and is not a verdict."


def clean(text: object) -> str:
    """Everything shown from a report, an answer or a ticket goes through here: secrets masked, PII replaced, then plain text."""
    return pii.scrub(secrets.redact(str(text)))[0]


def _label(cause: str) -> str:
    return cause.replace("_", " ")


def _load_report(client: ApiClient, investigation_id: str) -> Report | None:
    try:
        raw = client.report(investigation_id)
    except Unavailable as error:
        st.error(str(error))
        return None
    if raw is None:
        st.info("There is no validated report for this investigation yet. Evidence-only runs are not diagnoses.")
        return None
    try:
        return Report.model_validate(raw)
    except ValueError:
        st.error("The report did not match the expected format, so it is not shown.")
        return None


def pick_investigation(client: ApiClient) -> str | None:
    try:
        rows = client.investigations()
    except Unavailable as error:
        st.error(str(error))
        return None
    if not rows:
        st.info("No investigation yet. Start one on the Start page, or wait for the detector to raise an incident.")
        return None
    ids = [row["id"] for row in rows]
    preset = st.session_state.get("investigation_id")
    return st.selectbox("Investigation", ids, index=ids.index(preset) if preset in ids else 0, key="pick_investigation")


# ---- start ----------------------------------------------------------------------------------------
def start_view(client: ApiClient, limiter: RateLimiter) -> None:
    st.header("Start an investigation")
    try:
        incidents = client.incidents()
    except Unavailable as error:
        st.error(str(error))
        return
    open_ones = [row for row in incidents if row.get("state") in (None, "waiting", "open", "investigating")]
    if not open_ones:
        st.info("No open incident. The detector opens one when a monitor alarms; the presenter can inject one on Demo controls.")
        footer()
        return
    chosen = st.selectbox("Incident", [str(row["id"]) for row in open_ones])
    st.caption(
        "The investigator opens an investigation by itself when the detector raises an incident. It reads recorded data only and "
        "never changes the shop; any fix needs a separate, typed approval."
    )
    if st.button("Open the investigation for this incident") and not _limited(limiter):
        try:
            rows = client.investigations()
            match = next((row for row in rows if str(row.get("incident_id")) == chosen), None)
            if match is None:
                st.info("No investigation has opened for this incident yet. It queues within a minute of the alert; try again.")
            else:
                st.session_state["investigation_id"] = match["id"]
                state = STATE_TEXT.get(match.get("state"), clean(match.get("state") or "unknown"))
                st.success(f"Investigation {clean(match['id'])} selected ({state}). Open the Investigation page to follow it.")
        except Unavailable as error:
            st.error(str(error))
    footer()


# ---- verdict --------------------------------------------------------------------------------------
def render_verdict(report: Report) -> None:
    if not report.validated:
        st.warning(NOT_VALIDATED)
    outcome = report.outcome.replace("_", " ")
    one, two, three = st.columns(3)
    one.metric("Outcome", outcome)
    two.metric("Steps used (limit 10)", report.steps_used)
    three.metric("Model calls", report.model_calls)
    if report.headline:
        st.write(clean(report.headline))
    if report.abstain_reason:
        st.info(f"No cause is claimed: {clean(report.abstain_reason)}")
    if report.causes:
        st.subheader("Ranked causes")
        rows = [
            {
                "rank": i,
                "cause": _label(c.cause),
                "confidence": c.level,
                "explained share": f"{c.share:.0%}" if c.share is not None else clean(c.share_note or "not determined"),
                "claims": ", ".join(c.claim_ids),
            }
            for i, c in enumerate(report.causes, 1)
        ]
        st.dataframe(rows, hide_index=True, width="stretch")
        st.caption(
            "Confidence is a rubric applied by code to the evidence. Shares are code-computed estimates, not exact fractions."
        )


def verdict_view(client: ApiClient) -> None:
    st.header("Verdict")
    investigation_id = pick_investigation(client)
    if investigation_id and (report := _load_report(client, investigation_id)):
        render_verdict(report)
    footer()


# ---- evidence -------------------------------------------------------------------------------------
def render_evidence(report: Report) -> None:
    known = report.evidence_by_id()
    st.subheader("Claims and their citations")
    if not report.claims:
        st.info("This report makes no claims.")
    for claim in report.claims:
        icon = {"supports": "supports", "contradicts": "contradicts", "neutral": "neutral"}[claim.stance]
        item = known.get(claim.evidence_id)
        with st.expander(f"{claim.id} · {icon} · cites {claim.evidence_id}"):
            st.write(clean(claim.text))
            if item is None:
                st.error("This claim cites evidence the report does not contain.")
                continue
            st.caption(f"Evidence {item.id} from {item.tool}" + (" (provisional)" if item.provisional else ""))
            st.text(clean(item.summary))
            if claim.quote:
                st.text(f"quote: {clean(claim.quote)}")
            if item.numbers:
                st.json(item.numbers)
            for line in item.untrusted_text:
                st.text(clean(line))
            if item.untrusted_text:
                st.caption("Quoted text is untrusted: shown as plain text, never as instructions.")


def evidence_view(client: ApiClient) -> None:
    st.header("Evidence")
    investigation_id = pick_investigation(client)
    if investigation_id and (report := _load_report(client, investigation_id)):
        if not report.validated:
            st.warning(NOT_VALIDATED)
        render_evidence(report)
    footer()


# ---- follow-up chat -------------------------------------------------------------------------------------------
def followup_view(client: ApiClient, limiter: RateLimiter) -> None:
    st.header("Follow-up questions")
    investigation_id = pick_investigation(client)
    if not investigation_id:
        return
    report = _load_report(client, investigation_id)
    ready = bool(report and report.validated and not report.dangling_citations())
    history = st.session_state.setdefault(f"chat_{investigation_id}", [])
    for who, text in history:
        st.chat_message(who).text(text)  # plain text: the answer is model output and is never interpreted
    question = st.text_input("Question (maximum 300 characters)", max_chars=300, disabled=not ready, key="followup_q")
    if not ready:
        st.caption("Follow-up questions open after a validated report, so an answer can be checked against its evidence.")
    asked = st.button("Ask", disabled=not ready)
    if asked and question.strip() and not _limited(limiter):
        decision = refusal.classify(question)
        history.append(("user", clean(question)))
        if decision.refuse:
            history.append(("assistant", decision.message))
        else:
            try:
                answer = client.followup(investigation_id, question.strip())
                text = clean(answer.get("answer", ""))
                if answer.get("abstained"):
                    text = f"I cannot answer that from the recorded evidence. {text}".strip()
                cites = ", ".join(clean(c) for c in answer.get("citations", []))
                history.append(("assistant", text + (f"\n[cites: {cites}]" if cites else "")))
            except Unavailable as error:
                st.error(str(error))
        st.rerun()
    footer()


# ---- approval and undo ----------------------------------------------------------------------------
def approval_view(client: ApiClient, limiter: RateLimiter) -> None:
    st.header("Approval and undo")
    st.warning("Approving changes the demo shop only. Nothing runs until you type the approval phrase, and every step is logged.")
    investigation_id = pick_investigation(client)
    if not investigation_id:
        return
    try:
        plan = client.plan(investigation_id)
    except Unavailable as error:
        st.error(str(error))
        return
    if plan is None:
        st.info("No remediation plan: a plan exists only for a validated, confirmed cause with a catalogue action.")
        footer()
        return
    status = plan["status"]
    st.metric("Plan status", status)
    st.caption(f"Plan {clean(plan['plan_id'])} · hash {plan['hash'][:8]}")
    for step in plan["steps"]:
        with st.expander(f"Step {step['n']}: {clean(step['action'])} ({_label(step['cause'])})", expanded=True):
            st.text(f"target: {clean(step['target'])}")
            st.write(
                f"Expected effect: {clean(step['expected_effect'])}  \nRisk: {clean(step['risk'])}  \nUndo: {clean(step['undo'])}"
            )
            st.caption("Expected effect is a hope, not a result. Executing is not the same as recovery.")
    approver = st.text_input("Your name", key="approver", max_chars=60)

    def act(action: str, **body) -> None:
        if _limited(limiter):
            return
        try:
            client.plan_action(investigation_id, action, **body)
            st.success(f"{action} done.")
            st.rerun()
        except Unavailable as error:
            st.error(str(error))

    if status == "proposed":
        typed = st.text_input(f"Type {plan['approve_phrase']} to approve", key="typed_approve")
        if st.button("Approve", disabled=not (approver.strip() and typed.strip())):
            act("approve", approver=approver, typed=typed)
    elif status == "approved":
        if st.button("Execute on the demo shop"):
            act("execute")
    elif status in ("executed", "partial"):
        typed = st.text_input(f"Type {plan['undo_phrase']} to undo", key="typed_undo")
        if st.button("Undo", disabled=not (approver.strip() and typed.strip())):
            act("undo", approver=approver, typed=typed)
    else:
        st.info("This plan is finished. A new investigation is needed for another change.")
    st.subheader("Audit log")
    st.dataframe(
        [{"time": r["time"], "who": clean(r["actor"]), "event": r["event"]} for r in plan["audit"]],
        hide_index=True,
        width="stretch",
    )
    footer()


# ---- replay ---------------------------------------------------------------------------------------
def replay_view(replay_dir: Path) -> None:
    """Recorded investigations: {"label": str, "report": <Report JSON>} per *.json file. No model, no shop, no cost."""
    st.header("Replay")
    st.info("Replay mode shows recorded investigations. Nothing runs live: no model call, no shop change.")
    files = sorted(Path(replay_dir).glob("*.json")) if Path(replay_dir).is_dir() else []
    if not files:
        st.info("No recordings yet. Recordings are written by the record and replay tool (T15).")
        footer()
        return
    chosen = st.selectbox("Recording", [f.name for f in files])
    try:
        data = json.loads((Path(replay_dir) / chosen).read_text(encoding="utf-8"))
        report = Report.model_validate(data["report"])
    except (ValueError, KeyError, OSError):
        st.error("That recording could not be read.")
        return
    st.caption(f"Recorded run: {clean(data.get('label', chosen))}")
    render_verdict(report)
    render_evidence(report)
    footer()


# ---- evaluation results ---------------------------------------------------------------------------
def eval_runs(report_dir: Path) -> list[dict]:
    """Metric files under <report_dir>/eval/*.json:
    {"run_id", "split": "dev"|"heldout", "system", "synthetic": true, "n_items": int,
     "metrics": {name: {"value": float, "ci_low": float|None, "ci_high": float|None, "n": int, "target": float|None}}}"""
    out = []
    for path in sorted((Path(report_dir) / "eval").glob("*.json")) if (Path(report_dir) / "eval").is_dir() else []:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data.get("metrics"), dict) and data.get("system") and data.get("split"):
                out.append({**data, "file": path.name})
        except (ValueError, OSError):
            continue
    return out


def eval_results_section(report_dir: Path) -> bool:
    """Draw measured evaluation metrics; return False (and draw nothing) when there are none."""
    runs = eval_runs(report_dir)
    if not runs:
        return False
    for run in runs:
        st.write(
            f"**{clean(run['system'])}** · {clean(run['split'])} split · {run.get('n_items', '?')} items · {clean(run['file'])}"
        )
        rows = []
        for name, m in run["metrics"].items():
            low, high = m.get("ci_low"), m.get("ci_high")
            rows.append(
                {
                    "metric": clean(name),
                    "value": m.get("value"),
                    "95% interval": f"{low:.3f} to {high:.3f}" if low is not None and high is not None else "not reported",
                    "n": m.get("n"),
                    "target": m.get("target"),
                }
            )
        st.dataframe(rows, hide_index=True, width="stretch")
        if run.get("synthetic", True):
            st.caption("Synthetic shop data. Targets are goals, not results.")
    return True
