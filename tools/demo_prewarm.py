#!/usr/bin/env python3
"""Pre-warm the demo: wait for the detector to finish learning, inject one incident, wait until the detector raises it.

    uv run python tools/demo_prewarm.py                 # injects CL-01 into the running demo shop
    uv run python tools/demo_prewarm.py --incident CL-04 --no-inject   # only wait (an incident was injected another way)

Why this exists: the detector alerts about 10 to 15 minutes after a fault (a 5-minute bucket, then 5 minutes for the sessions
in it to finish, then a 30-second poll), and for about 10 minutes after a fresh start its monitors say "learning". A live demo
should not wait for that on stage: run this about 25 minutes before the meeting, then open the Streamlit app and the incident
is already there. It talks to the demo shop's operator routes (demo mode must be on) and the investigator's read-only API.
It reads no key.
"""

import argparse
import sys
import time
from collections import Counter

import httpx


def _get(client: httpx.Client, url: str):
    try:
        response = client.get(url)
        return response.json() if response.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--shop", default="http://127.0.0.1:8100")
    parser.add_argument("--investigator", default="http://127.0.0.1:8200")
    parser.add_argument("--incident", default="CL-01", help="the scripted incident to inject (see the Demo controls page)")
    parser.add_argument("--no-inject", action="store_true", help="do not inject; only wait for an incident")
    parser.add_argument("--max-minutes", type=float, default=40.0)
    parser.add_argument("--poll", type=float, default=20.0, help="seconds between checks")
    args = parser.parse_args()
    started = time.monotonic()
    deadline = started + args.max_minutes * 60

    def minutes() -> str:
        return f"{(time.monotonic() - started) / 60:4.1f} min"

    with httpx.Client(timeout=15.0) as client:
        while _get(client, args.shop + "/healthz") is None or _get(client, args.investigator + "/healthz") is None:
            if time.monotonic() > deadline:
                print("the shop or the investigator did not answer: is the stack running (docker compose up / rca start)?")
                return 1
            time.sleep(args.poll)
        print(f"{minutes()}  shop and investigator are up")

        while True:  # learning ends about 10 minutes after a fresh start; injecting earlier would hide the fault in the learning
            data = _get(client, args.investigator + "/api/monitors") or {"monitors": []}
            states = Counter(row["status"] for row in data["monitors"])
            if states.get("ok", 0) + states.get("alarm", 0) >= 1:
                break
            print(f"{minutes()}  detector still learning: {dict(states)}")
            if time.monotonic() > deadline:
                return 1
            time.sleep(args.poll)
        print(f"{minutes()}  detector is live: {dict(states)}")

        if not args.no_inject:
            response = client.post(args.shop + "/operator/inject", json={"incident": args.incident})
            if response.status_code != 200:
                print(f"{minutes()}  inject refused (HTTP {response.status_code}): {response.text[:200]}")
                return 1
            print(f"{minutes()}  injected {args.incident}; the detector should alert in about 10 to 15 minutes")

        while True:
            incidents = _get(client, args.investigator + "/api/incidents") or []
            if incidents:
                first = incidents[0]
                print(f"{minutes()}  incident {first['id']} raised: {first.get('title')} (alert {first.get('alert_time')})")
                investigations = (_get(client, args.investigator + "/api/investigations") or {}).get("investigations", [])
                for row in investigations:
                    print(f"{minutes()}  investigation {row['id']}: {row['state']}")
                print("ready: open http://127.0.0.1:8501 (Monitors and incidents, then Investigation)")
                return 0
            if time.monotonic() > deadline:
                print("no incident after the maximum wait; check the Monitors page")
                return 1
            print(f"{minutes()}  waiting for the alert")
            time.sleep(args.poll)


if __name__ == "__main__":
    sys.exit(main())
