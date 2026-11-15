"""`rca inject`: talk to the running shop's operator API (plan step 2).

rca inject --list            the incidents of the checklist
rca inject CL-01 --preview   what injecting CL-01 would change, without changing anything
rca inject CL-01             inject it now
rca inject --reset           put the shop back to its baseline
"""

import json
import sys
import urllib.error
import urllib.request

from rca.core.config import get_settings


def call(method: str, path: str, port: int | None = None, body: dict | None = None) -> tuple[int, dict | list]:
    """One request to the operator API: (status, decoded body). A connection problem raises ConnectionError with advice."""
    port = port or get_settings().world_port
    data = json.dumps(body or {}).encode() if method == "POST" else None
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}", method=method, data=data, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310  a fixed http URL on localhost
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        body = json.load(error)
        return error.code, body.get("detail", body)
    except urllib.error.URLError as error:
        raise ConnectionError(
            f"cannot reach the shop on port {port} ({error.reason}). Is it running? Start it with `rca start`."
        ) from None


def show_incidents(rows: list[dict]) -> None:
    for row in rows:
        role = f"  [demo {row['demo_role']}]" if row["demo_role"] else ""
        print(f"{row['id']}  {row['kind']:<18} {row['size']:<6} {row['title']}{role}")


def show_preview(plan: dict) -> None:
    print(f"{plan['id']}: {plan['title']}")
    for heading, key in (
        ("Changes", "changes"),
        ("Change-log decoys", "decoys"),
        ("Data quirks", "quirks"),
        ("Text artifacts", "artifacts"),
    ):
        print(f"\n{heading}:" + ("  none" if not plan[key] else ""))
        for item in plan[key]:
            when = item.get("when_minutes", item.get("from_minutes", 0))
            what = item.get("what") or " ".join(f"{k}={v}" for k, v in item.items() if k != "when_minutes")
            print(f"  {when:>7.1f} min  {what}")


def run(incident: str | None, list_only: bool, preview: bool, reset: bool, port: int | None = None) -> int:
    try:
        if list_only:
            status, body = call("GET", "/operator/incidents", port)
        elif reset:
            status, body = call("POST", "/operator/reset", port)
        elif incident and preview:
            status, body = call("GET", f"/operator/preview/{incident}", port)
        elif incident:
            status, body = call("POST", "/operator/inject", port, {"incident": incident})
        else:
            print("rca inject: give an incident (for example CL-01), or --list, or --reset", file=sys.stderr)
            return 2
    except ConnectionError as error:
        print(f"rca inject: {error}", file=sys.stderr)
        return 1
    if status != 200:
        print(f"rca inject: refused ({status}): {body.get('error', body) if isinstance(body, dict) else body}", file=sys.stderr)
        return 1
    if list_only:
        show_incidents(body)
    elif preview and incident:
        show_preview(body)
    else:
        print(json.dumps(body, indent=2))
    return 0
