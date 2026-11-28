"""Run queued read-only checks and gate confirmed re-tests through model ranking."""

import asyncio
import json
import logging
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from rca.agent.runner import collect, rank_collected
from rca.agent.store import InvestigationStore
from rca.core.clock import Clock
from rca.core.config import get_settings
from rca.core.constants import LIMITS
from rca.detector.service import IncidentService
from rca.llm.gateway import CallLog, Gateway
from rca.obs import get_tracer
from rca.telemetry import reader
from rca.tools import IncidentContext, ToolContext

LOGGER = logging.getLogger(__name__)
INTERVAL_SECONDS = 30
CORPUS = Path(__file__).resolve().parents[3] / "corpus"


def sync_operator_episodes(service: IncidentService, investigations: InvestigationStore, data_dir: Path) -> None:
    """Mirror public reset/inject markers, never the sealed operator truth or fault label."""
    path = data_dir / "telemetry.db"
    if not path.exists():
        return
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='operator_episodes'").fetchone() is None:
            return
        episodes = db.execute("SELECT id,ts,action FROM operator_episodes ORDER BY id").fetchall()
    if not episodes:
        return
    for episode_id, timestamp, action in episodes:
        if action == "reset":
            service.manager.close_for_reset(episode_id, datetime.fromisoformat(timestamp))
            investigations.close_reset(timestamp)
        else:
            injected_at = datetime.fromisoformat(timestamp)
            service.manager.open_injected_episode(episode_id, injected_at)
            if service.detector is not None:
                service.detector.begin_episode(injected_at)


def enqueue_waiting(service: IncidentService, investigations: InvestigationStore) -> list[str]:
    """Mirror detector waiting incidents oldest-first, without overwriting existing work."""
    created = []
    with service.store.connect() as db:
        latest_reset = db.execute(
            "SELECT ts FROM events WHERE kind='reset_episode_applied' ORDER BY id DESC LIMIT 1"
        ).fetchone()
    for incident in service.manager.queue():
        if latest_reset and incident["trigger_bucket"] and incident["trigger_bucket"] < latest_reset["ts"]:
            continue  # a pre-reset replay is not a new incident to investigate
        investigation_id = f"INV-{incident['id']}"
        if investigations.start(investigation_id, str(incident["id"])):
            created.append(investigation_id)
    return created


def retry_pending_ranking(
    service: IncidentService, investigations: InvestigationStore, gateway: Gateway | None = None
) -> str | None:
    """Resume a reviewer-requested config retry from saved evidence, never from the note body."""
    pending = investigations.next_model_retry()
    if pending is None:
        return None
    try:
        settings = get_settings()
    except ValueError as exc:
        LOGGER.warning("model settings invalid; retry remains queued: %s", exc)
        return None
    if not settings.llm_configured or not investigations.claim_model_retry(pending["id"]):
        return None
    model = gateway or Gateway(settings, log=CallLog(investigations.path))
    asyncio.run(rank_collected(pending["id"], service.spec, investigations, model, retry_pre_network=True))
    return pending["id"]


def collect_pending(
    service: IncidentService, investigations: InvestigationStore, data_dir: Path, clock: Clock,
    gateway: Gateway | None = None,
) -> str | None:
    """Run one oldest ready checklist; an injected episode waits for detector alarms."""
    skipped: list[str] = []
    while pending := investigations.next_pending(tuple(skipped)):
        incident = service.store.get(int(pending["incident_id"]))
        if incident is None or incident["state"] == "closed" or incident["slices"]:
            break
        if incident["title"] != "Injected episode — awaiting detector alarm":
            break
        # No transition is also a result: after enough final post-injection data,
        # stop waiting rather than leaving an investigation queued indefinitely.
        onset = datetime.fromisoformat(incident["opened_at"])
        final_end = reader.last_final_end(clock.now(), LIMITS.bucket_minutes, LIMITS.session_window_minutes)
        if final_end >= reader.floor_to(onset, LIMITS.bucket_minutes) + timedelta(minutes=30):
            if investigations.claim(pending["id"]):
                reason = "no new detector alarm by the 30-minute deadline; check telemetry coverage"
                if service.detector is None:
                    reason = "detector unavailable; cannot assess post-injection data"
                elif all(state.detail == "no baseline" for state in service.detector.view().values()):
                    reason = "detector has no usable clean baseline; no alarm or diagnosis is possible"
                investigations.finish_incomplete(pending["id"], reason)
            skipped.append(pending["id"])
            continue
        skipped.append(pending["id"])
    if pending is None:
        return None
    incident = service.store.get(int(pending["incident_id"]))
    ranking_ready = any(event["type"] == "ranking_ready" for event in investigations.events_after(0, pending["id"]))
    if incident is None or (incident["state"] == "closed" and pending["state"] != "awaiting_retest" and not (
        pending["state"] == "interrupted" and ranking_ready
    )):
        if investigations.claim(pending["id"]):
            investigations.finish_incomplete(pending["id"], "incident missing or closed before collection could resume")
        return None  # never diagnose an uncollected closed incident
    alarms = service.store.alarms(incident["id"])
    if not alarms and incident["title"] == "Injected episode — awaiting detector alarm":
        return None  # pending real alert: no evidence or diagnosis from injection alone
    primary = min(alarms, key=lambda alarm: (alarm["alarm_time"], -alarm["s"], alarm["monitor"]))["monitor"] if alarms else None
    if pending["state"] == "awaiting_retest" and incident["trigger_bucket"] and primary:
        events = investigations.events_after(0, pending["id"])
        last = next((json.loads(event["payload"]) for event in reversed(events)
                     if event["type"] == "retest_result"), None)
        if last and last["status"] == "waiting" and last.get("start"):
            monitor = service.manager.monitors[primary]
            start = datetime.fromisoformat(last["start"])
            next_end = start + timedelta(minutes=2 * LIMITS.bucket_minutes if last.get("end") else LIMITS.bucket_minutes)
            next_final = reader.final_at(next_end, LIMITS.session_window_minutes, monitor.session_attributed)
            deadline = datetime.fromisoformat(incident["alert_time"]) + timedelta(minutes=10)
            if reader.naive_utc(clock.now()) < min(next_final, deadline):
                return None  # no new final bucket: don't reclaim or append identical retest events
    slices = tuple(entry["name"] for entry in incident["slices"] if entry["kind"] == "monitor")
    context = IncidentContext(
        onset=datetime.fromisoformat(incident["estimated_onset"]),
        trigger_bucket=datetime.fromisoformat(incident["trigger_bucket"]) if incident["trigger_bucket"] else None,
        slices=((primary,) + tuple(name for name in slices if name != primary)) if primary else slices,
        started=datetime.fromisoformat(incident["alert_time"] or incident["opened_at"]),
    )
    tool_context = ToolContext.open(data_dir, service.spec, clock.now(), context, excluded=service.manager.excluded)
    try:
        # tracing hook (rca.obs): tool calls in this block belong to this investigation's trace; a no-op unless configured
        with get_tracer().investigation(pending["id"]):
            if pending["state"] == "interrupted" and ranking_ready:
                if not investigations.claim(pending["id"]):
                    return None
            else:
                collect(pending["id"], str(incident["id"]), tool_context, investigations, CORPUS, defer_ranking=True)
            if investigations.get(pending["id"])["state"] == "running" and any(
                event["type"] == "ranking_ready" for event in investigations.events_after(0, pending["id"])
            ):
                model = gateway or Gateway(get_settings(), log=CallLog(investigations.path))
                asyncio.run(rank_collected(pending["id"], service.spec, investigations, model, context=tool_context))
    finally:
        tool_context.telemetry.close()
    return pending["id"]


async def watch_queue(
    service: IncidentService, investigations: InvestigationStore, clock: Clock, data_dir: Path, *, demo_mode: bool = False
) -> None:
    """Pick up existing incidents; run read-only evidence checks sequentially outside the event loop."""
    investigations.interrupt_running()
    while True:
        try:
            sync_operator_episodes(service, investigations, data_dir)
            enqueue_waiting(service, investigations)
            if not demo_mode:
                await asyncio.to_thread(collect_pending, service, investigations, data_dir, clock)
                await asyncio.to_thread(retry_pending_ranking, service, investigations)
        except Exception:
            LOGGER.exception("investigation collection failed; checkpoint retained for restart")
        await clock.sleep(INTERVAL_SECONDS)
