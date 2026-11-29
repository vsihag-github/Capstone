#!/usr/bin/env bash
# Real investigations, traced in Langfuse: each run builds an isolated synthetic shop history (their offline fixture,
# tools/fast_alarm.py), lets the real detector raise the alarm, then runs the real checklist and the real model ranking
# through the gateway against the configured Qwen3-8B endpoint. One request at a time; about 1-3 model calls per run.
# Needs .env with LLM_* and LANGFUSE_* (never printed). Usage: bash tools/langfuse_demo_traces.sh [runs, default 3]
set -euo pipefail
cd "$(dirname "$0")/.."
RUNS="${1:-3}"
exec uv run --env-file .env --with 'langfuse==5.2.0' python - "$RUNS" <<'PY'
import asyncio, json, sys, tempfile
from datetime import UTC, timedelta
from pathlib import Path

ROOT = Path.cwd()
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tools")]
from fast_alarm import FAULT_AT, SPEC, run as alarm_run  # noqa: E402
from rca.agent.queue import collect_pending  # noqa: E402
from rca.agent.store import InvestigationStore  # noqa: E402
from rca.core.clock import FakeClock  # noqa: E402
from rca.core.config import get_settings  # noqa: E402
from rca.detector.service import IncidentService  # noqa: E402
from rca.llm.gateway import CallLog, Gateway  # noqa: E402
from rca.obs import get_tracer  # noqa: E402

tracer, settings = get_tracer(), get_settings()
if not tracer.enabled or not settings.llm_configured:
    sys.exit("set LLM_BASE_URL, LLM_API_KEY and the three LANGFUSE_* variables in .env first")
for n in range(int(sys.argv[1])):
    with tempfile.TemporaryDirectory(prefix="rca-trace-") as temp:
        folder = Path(temp)
        alarm_run(folder, cause_backed=n % 2 == 1)  # alternate: KPI-only fault, then a fault with a published price change
        clock = FakeClock(FAULT_AT.replace(tzinfo=UTC) + timedelta(minutes=21))
        service = IncidentService.open(folder, clock, SPEC)
        service.loop.tick()
        store = InvestigationStore(folder / "investigator.db", clock)
        gateway = Gateway(settings, log=CallLog(store.path), sleep=asyncio.sleep)
        investigation = collect_pending(service, store, folder, clock, gateway)
        row = store.get(investigation)
        print(json.dumps({"run": n + 1, "investigation": investigation, "state": row["state"],
                          "tool_calls": row["tool_calls"], "model_calls": row["model_calls"]}))
        service.telemetry.close()
tracer.close()
print("flushed; open the Langfuse dashboard, Tracing, and filter by name = investigation")
PY
