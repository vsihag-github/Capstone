"""Offline alarm -> evidence -> re-test -> honest abstention or bounded RAG -> UI snapshot.

No live shop, credentials, truth, or confirmed cause. From the repo root:
    uv run python tools/fast_workflow.py          # KPI-only fixture: abstention
    uv run python tools/fast_workflow.py --rag    # timestamped price hint: dated RAG
"""

import asyncio
import json
import re
import shutil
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


def run(folder: Path, *, rag: bool = False) -> dict:
    """Exercise production handoff and evidence gates over disposable synthetic DBs."""
    alarm = alarm_run(folder, cause_backed=rag)
    if rag:
        index = ROOT / "data/corpus.db"
        if not index.exists():
            raise FileNotFoundError("build the dated corpus index first: uv run rca build-corpus --allow-incomplete")
        shutil.copyfile(index, folder / "corpus.db")
    clock = FakeClock(FAULT_AT.replace(tzinfo=UTC) + timedelta(minutes=21))
    service = IncidentService.open(folder, clock, SPEC)
    service.loop.tick()  # replay final telemetry on restart; alarm IDs must remain idempotent
    investigations = InvestigationStore(folder / "investigator.db", clock)
    proposal = ({"abstain": False, "candidates": [{"cause": "price_promo", "confidence": "low",
                 "supports": ["price.change_in_log", "price.cart_per_click_drop"],
                 "contradicts": ["price_promo.promo_code_errors"],
                 "rationale": "A published price change overlaps the simulated cart shortfall; causation unverified"}],
                 "uncertainty": "A temporal match is not a confirmed cause"} if rag else
                {"abstain": True, "candidates": [],
                 "uncertainty": "No cause-backed signals in this synthetic KPI-only fixture"})
    # Only the model response is scripted. Signal labels and citations come from
    # the real checklist, so validation fails closed if the fixture evidence drifts.
    scripted = FakeLLM(json.dumps(proposal))
    settings = Settings(llm_api_key="offline-placeholder", llm_base_url="https://example.invalid/v1")
    model = Gateway(settings, client=ModelClient(settings, transport=scripted.transport()),
                    log=CallLog(investigations.path), sleep=lambda _: asyncio.sleep(0))
    result = collect_pending(service, investigations, folder, clock, model)
    investigation_id = alarm["investigations_queued"][0]
    row = investigations.get(investigation_id)
    events = [event["type"] for event in investigations.events_after(0, investigation_id)]
    expected = "report_ready" if rag else "awaiting_human_review"
    if result != investigation_id or row["state"] != expected:
        proposals = [json.loads(e["payload"]) for e in investigations.events_after(0, investigation_id)
                     if e["type"] == "ranking_proposed"]
        price_labels = [(p['signal'], p['label']) for event in investigations.events_after(0, investigation_id)
                        if event['type'] == 'evidence_labelled'
                        for p in (json.loads(event['payload']),) if p['signal'].startswith(('price.', 'price_promo.'))]
        raise RuntimeError(f"synthetic fixture did not reach {expected}: {row['state']}; "
                           f"validation={[p['validation_errors'] for p in proposals[:1]]}; labels={price_labels}")
    if rag:
        if not (row["report"] and json.loads(row["report"])["outcome"] == "inconclusive"
                and json.loads(row["report"])["validated"] is False):
            raise RuntimeError("RAG fixture must never publish a confirmed cause")
        if not events.index("ranking_validated") < events.index("historical_hints_result") < events.index("report_ready"):
            raise RuntimeError("historical retrieval did not follow a validated ranking")
    elif row["report"] is not None or any(kind in events for kind in
                                           ("ranking_validated", "historical_hints_result", "report_ready")):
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
            "events": events, "report": json.loads(row["report"]) if row["report"] else None,
            "historical_hints": next((json.loads(event["payload"]) for event in investigations.events_after(0, investigation_id)
                                      if event["type"] == "historical_hints_result"), None), "html": html}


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
    import argparse

    parser = argparse.ArgumentParser(description="Isolated synthetic investigation; never modifies live shop data")
    parser.add_argument("--rag", action="store_true", help="price-change evidence -> validated hypothesis -> dated RAG")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="rca-workflow-data-") as temp:
        result = run(Path(temp), rag=args.rag)
    # Keep only the rendered snapshot, not private DBs or generated telemetry.
    output = Path(mkdtemp(prefix="rca-workflow-view-")) / "investigation.html"
    output.write_text(snapshot(result.pop("html")), encoding="utf-8")
    result["snapshot"] = output.as_uri()
    result.pop("events")  # event trace is on the page; the CLI prints a short summary
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
