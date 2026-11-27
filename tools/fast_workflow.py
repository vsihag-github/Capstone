"""Offline alarm -> evidence -> fresh-data re-test -> honest model abstention -> UI snapshot.

No live shop, credentials, truth, or cause are involved. Run from the repo root:
    uv run python tools/fast_workflow.py
"""

import asyncio
import json
import re
import sys
from datetime import UTC, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "tools"))

from fast_alarm import FAULT_AT, SPEC  # noqa: E402
from fast_alarm import run as alarm_run  # noqa: E402

from doubles.fake_llm import FakeLLM  # noqa: E402
from rca.agent.queue import collect_pending  # noqa: E402
from rca.agent.store import InvestigationStore  # noqa: E402
from rca.console.app import app  # noqa: E402
from rca.core.clock import FakeClock  # noqa: E402
from rca.core.config import Settings  # noqa: E402
from rca.detector.service import IncidentService  # noqa: E402
from rca.llm.client import ModelClient  # noqa: E402
from rca.llm.gateway import CallLog, Gateway  # noqa: E402


def run(folder: Path) -> dict:
    """Exercise production handoff and evidence gates over disposable synthetic DBs."""
    alarm = alarm_run(folder)
    clock = FakeClock(FAULT_AT.replace(tzinfo=UTC) + timedelta(minutes=21))
    service = IncidentService.open(folder, clock, SPEC)
    service.loop.tick()  # replay final telemetry on restart; alarm IDs must remain idempotent
    investigations = InvestigationStore(folder / "investigator.db", clock)
    scripted = FakeLLM(json.dumps({"abstain": True, "candidates": [],
                                   "uncertainty": "No cause-backed signals in this synthetic KPI-only fixture"}))
    settings = Settings(llm_api_key="offline-placeholder", llm_base_url="https://example.invalid/v1")
    model = Gateway(settings, client=ModelClient(settings, transport=scripted.transport()),
                    log=CallLog(investigations.path), sleep=lambda _: asyncio.sleep(0))
    result = collect_pending(service, investigations, folder, clock, model)
    investigation_id = alarm["investigations_queued"][0]
    row = investigations.get(investigation_id)
    events = [event["type"] for event in investigations.events_after(0, investigation_id)]
    if result != investigation_id or row["state"] != "awaiting_human_review" or row["report"] is not None:
        raise RuntimeError("synthetic no-cause fixture did not safely abstain")
    if "ranking_validated" in events or "historical_hints_result" in events or "report_ready" in events:
        raise RuntimeError("no-cause fixture produced an unsupported ranking or report")
    previous_incidents, previous_investigations = app.state.incidents, app.state.investigations
    app.state.incidents, app.state.investigations = service, investigations
    try:
        page = TestClient(app).get(f"/investigations/{investigation_id}")
        if page.status_code != 200:
            raise RuntimeError(f"investigation page returned {page.status_code}")
        html = page.text
    finally:
        app.state.incidents, app.state.investigations = previous_incidents, previous_investigations
        service.telemetry.close()
    return {"synthetic_only": True, "alarm": alarm, "investigation_id": investigation_id,
            "state": row["state"], "tool_calls": row["tool_calls"], "model_calls": row["model_calls"],
            "retest": next(json.loads(e["payload"])["status"] for e in reversed(investigations.events_after(0, investigation_id))
                           if e["type"] == "retest_result"),
            "events": events, "report": None, "html": html}


def snapshot(html: str) -> str:
    """Make the rendered page self-contained, conspicuously synthetic, and non-interactive."""
    css = (ROOT / "src/rca/console/static/app.css").read_text(encoding="utf-8")
    html = html.replace('<link rel="stylesheet" href="/static/app.css">', f"<style>{css}</style>")
    html = html.replace('<body class="', '<body class="', 1).replace(
        '<main id="main"',
        '<div role="status" style="background:#78350f;color:white;padding:1rem;text-align:center;font-weight:bold">'
        'OFFLINE SYNTHETIC TEST — not a live alarm, verified cause, or remediation</div><main id="main"', 1,
    )
    html = re.sub(r'<form\b[^>]*>.*?</form>',
                  '<p>Offline snapshot: review actions are disabled.</p>', html, flags=re.DOTALL)
    return re.sub(r'href="/(?!/)[^"]*"', 'href="#offline-snapshot"', html)


def main() -> None:
    with TemporaryDirectory(prefix="rca-workflow-data-") as temp:
        result = run(Path(temp))
    # Keep only the rendered snapshot, not private DBs or generated telemetry.
    output = Path(mkdtemp(prefix="rca-workflow-view-")) / "investigation.html"
    output.write_text(snapshot(result.pop("html")), encoding="utf-8")
    result["snapshot"] = output.as_uri()
    result.pop("events")  # event trace is on the page; the CLI prints a short summary
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
