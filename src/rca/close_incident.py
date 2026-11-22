"""Explicit local operator CLI for a selected detector incident (not a shop reset)."""

import sys

import httpx

from rca.core.config import get_settings


def run(incident_id: int, reason: str | None, confirm: bool, port: int | None = None) -> int:
    if incident_id < 1:
        print("rca close-incident: incident ID must be positive", file=sys.stderr)
        return 2
    if confirm and (reason is None or not 3 <= len(reason.strip()) <= 300):
        print("rca close-incident: --confirm requires --reason (3–300 characters)", file=sys.stderr)
        return 2
    base = f"http://127.0.0.1:{port if port is not None else get_settings().investigator_port}"
    try:
        with httpx.Client(base_url=base, trust_env=False, timeout=10) as client:
            response = client.get(f"/api/incidents/{incident_id}")
            if response.status_code != 200:
                print(f"rca close-incident: lookup failed ({response.status_code}): {response.text}", file=sys.stderr)
                return 1
            incident = response.json()
            if "last_activity" not in incident or "latest_event_id" not in incident:
                print("rca close-incident: the running investigator is too old; restart it to load this command", file=sys.stderr)
                return 1
            print(f"Incident {incident_id}: {incident['state']} — {incident['title']}")
            print(f"Last alarm activity: {incident['last_activity']} UTC (event {incident['latest_event_id']})")
            if not confirm:
                print("Preview only. To close, run: rca close-incident "
                      f"{incident_id} --reason 'your explanation' --confirm")
                print("This will NOT reset a fault, clear monitor alarms or restart an incomplete investigation.")
                return 0
            result = client.post(
                f"/api/operator/incidents/{incident_id}/close",
                headers={"X-RCA-Operator": "cli"},
                json={"reason": reason.strip(), "expected_last_activity": incident["last_activity"],
                      "expected_event_id": incident["latest_event_id"]},
            )
            if result.status_code != 200:
                print(f"rca close-incident: refused ({result.status_code}): {result.text}", file=sys.stderr)
                return 1
            closed = result.json()
            print(f"Incident {incident_id} manually closed at {closed['closed_at']} UTC. {closed['warning']}")
            return 0
    except httpx.HTTPError as exc:
        print(f"rca close-incident: investigator on {base} unavailable ({type(exc).__name__})", file=sys.stderr)
        return 1
