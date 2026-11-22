#!/usr/bin/env python3
"""Live check of Langfuse tracing (task T16, the [live] half): does one investigation's trace really reach the dashboard?

    uv run python tools/smoke_langfuse.py            # reads ./.env (names only are printed, never values)

It needs LANGFUSE_HOST, LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY (tracing is a no-op unless all three are set) and, for
the LLM span, the chat endpoint. It authenticates, runs ONE investigation named INV-SMOKE-<id> with one real Qwen3-8B call
(through
the Gateway, so the span comes from the production hook) and one tool span, ends and flushes it, then reads the
observations back from Langfuse and prints the trace link. Exit code 0 only when the three expected spans are found on the server.
"""

import argparse
import asyncio
import sys
import time
import uuid
from pathlib import Path

from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parent))
from smoke_endpoints import BAD, NOTE, OK, ROOT, load_env  # noqa: E402

from rca.core.config import Settings  # noqa: E402
from rca.llm.gateway import CallBudget, Gateway, ModelOutputInvalid, ModelUnavailable  # noqa: E402
from rca.obs.tracing import ENV, Tracer, build, configured, set_tracer, tool_span  # noqa: E402

HOSTS = ("https://cloud.langfuse.com (EU region)", "https://us.cloud.langfuse.com (US region)")


class Reply(BaseModel):
    ok: bool


def names_on_server(client, trace_id: str) -> set[str]:
    """The observation names Langfuse holds for this trace (an empty set if the read fails)."""
    response = client.api.observations.get_many(trace_id=trace_id, limit=100)
    rows = getattr(response, "data", None) or []
    return {str(getattr(row, "name", None) or (row.get("name") if isinstance(row, dict) else "")) for row in rows}


async def run(wait_seconds: int) -> int:
    import os

    missing = [name for name in ENV if not os.environ.get(name, "").strip()]
    if missing:
        print(f"{BAD} not configured, missing: {', '.join(missing)}")
        if "LANGFUSE_HOST" in missing:
            print("  Set LANGFUSE_HOST in .env to the region your project lives in:")
            for host in HOSTS:
                print(f"    {host}")
        return 2
    assert configured()
    tracer = build()
    if not isinstance(tracer, Tracer):
        print(f"{BAD} the tracer could not be created (the SDK or a setting is broken); tracing stayed a no-op")
        return 1
    set_tracer(tracer)
    host = os.environ["LANGFUSE_HOST"].strip()
    capture = "on" if tracer.capture_content else "off (metadata only)"
    print(f"  host={host} public key=set secret key=set content capture={capture}")

    try:
        authed = bool(tracer.client.auth_check())
    except Exception as error:  # noqa: BLE001
        print(f"{BAD} could not reach Langfuse: {type(error).__name__}")
        return 1
    if not authed:
        print(f"{BAD} Langfuse rejected the keys at {host}: wrong region (host) or wrong key pair for this project")
        return 1
    print(f"{OK} authenticated against {host}")

    investigation = f"INV-SMOKE-{uuid.uuid4().hex[:8]}"
    settings = Settings.from_env()
    llm_ok = True
    with tracer.investigation(investigation):
        with tool_span("smoke_tool", {"stage": "checkout", "window_minutes": 30}) as done:
            time.sleep(0.05)
            done(None)
        if settings.missing_llm_variables():
            print(f"{NOTE} chat endpoint not configured ({', '.join(settings.missing_llm_variables())}): no LLM span")
            llm_ok = False
        else:
            try:
                gateway, budget = Gateway(settings), CallBudget(limit=2)
                question = "Is the service up?"
                system = 'Return JSON only: {"ok": true}'
                answer = await gateway.chat_json(system, question, "extra_checks", investigation, budget, Reply)
                print(f"{OK} one real Qwen3-8B call through the Gateway -> {answer!r}")
            except (ModelUnavailable, ModelOutputInvalid) as error:
                print(f"{BAD} the LLM call failed ({type(error).__name__}: {error}); the trace will miss its LLM span")
                llm_ok = False
    root = tracer._roots.get(investigation)  # the root span (private on purpose: the smoke test needs its trace id)
    trace_id = getattr(root, "trace_id", None)
    tracer.end_investigation(investigation, "smoke_ok")
    tracer.flush()

    if not trace_id:
        print(f"{BAD} no trace id was created for {investigation}")
        return 1
    expected = {"investigation", "tool:smoke_tool"} | ({"llm:extra_checks"} if llm_ok else set())
    found: set[str] = set()
    deadline = time.monotonic() + wait_seconds
    while time.monotonic() < deadline:
        try:
            found = names_on_server(tracer.client, trace_id)
        except Exception as error:  # noqa: BLE001
            print(f"{NOTE} reading the trace back failed once ({type(error).__name__}); retrying")
        if expected <= found:
            break
        time.sleep(3)
    missing_spans = sorted(expected - found)
    try:
        link = tracer.client.get_trace_url(trace_id=trace_id)
    except Exception:  # noqa: BLE001
        link = f"(trace id {trace_id})"
    if missing_spans:
        print(f"{BAD} after {wait_seconds} s the server holds {sorted(found) or 'nothing'}; missing {missing_spans}")
        print(f"  Open {link} to look, or rerun with a longer --wait (ingestion can lag).")
        tracer.close()
        return 1
    print(f"{OK} the server holds the trace {investigation}: {', '.join(sorted(found))}")
    print(f"  {link}")
    tracer.close()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--env", default=str(ROOT / ".env"), help="a .env file to read first (default: ./.env if present)")
    parser.add_argument("--wait", type=int, default=45, help="seconds to wait for Langfuse to ingest the trace")
    args = parser.parse_args()
    load_env(Path(args.env))
    print("Langfuse tracing smoke test (keys are never printed)\n")
    code = asyncio.run(run(args.wait))
    print(f"\nRESULT: {'PASS' if code == 0 else 'FAIL' if code == 1 else 'NOT CONFIGURED'}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
