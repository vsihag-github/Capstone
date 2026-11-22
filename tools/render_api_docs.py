#!/usr/bin/env python3
"""Export the OpenAPI documents of the programs, capture real example calls, and render docs/API.md from them.

    uv run python tools/render_api_docs.py              # write docs/API.md from the committed JSON (fast, offline, deterministic)
    uv run python tools/render_api_docs.py --check      # exit 1 if docs/API.md is not what the committed JSON renders to
    uv run python tools/render_api_docs.py --export     # rewrite docs/api/*.openapi.json from the code (fast)
    uv run python tools/render_api_docs.py --capture    # run the programs in-process on a scratch folder, rewrite examples.json
                                                        # (about 40 seconds: builds the catalog and a week of history)
    uv run python tools/render_api_docs.py --export --capture   # then run without flags to render

Why three steps: the OpenAPI documents come from the code, the examples are real responses captured from the running programs on
synthetic data (so they change with every run: clock times, ids), and the page is a pure function of both plus the hand-written
descriptions in `docs/api/descriptions.json`. Rendering twice gives the same bytes. `tests/unit/test_render_api_docs.py` checks
that equal what the code produces now, that every route has a description, that the page equals the render, and
that the captured calls still return the recorded status codes.

The capture never reads `.env` or any key, removes `LLM_*`, `EMBEDDINGS_*` and `LANGFUSE_*` from its own process, switches the
shopper simulator off, and writes only inside a scratch folder.
"""

import argparse
import contextlib
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API_DIR = ROOT / "docs" / "api"
PAGE = ROOT / "docs" / "API.md"
OPENAPI_FILES = {
    "shop": API_DIR / "shop.openapi.json",
    "investigator": API_DIR / "investigator.openapi.json",
    "remediation": API_DIR / "remediation.openapi.json",
}
EXAMPLES = API_DIR / "examples.json"
DESCRIPTIONS = API_DIR / "descriptions.json"


# ---------------------------------------------------------------------------------------------------------------- export
def _remediation_app():
    """The approval routes are a library router (`build_router`), not mounted in the investigator yet; a scratch app shows them."""
    from fastapi import FastAPI

    from rca.remediation.api import build_router

    app = FastAPI(title="rca remediation (library router, not mounted)")
    app.include_router(build_router(None, lambda _id: None))  # type: ignore[arg-type]
    return app


def export_openapi() -> dict[str, dict]:
    from rca.console.app import app as investigator
    from rca.shop.app import app as shop

    return {"shop": shop.openapi(), "investigator": investigator.openapi(), "remediation": _remediation_app().openapi()}


def dumps(data) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


# ---------------------------------------------------------------------------------------------------------------- capture
def shorten(value, depth=0):
    """A response made short enough to read: lists keep three items, long text is cut. The marker says what was left out."""
    if isinstance(value, list):
        kept = [shorten(v, depth + 1) for v in value[:3]]
        return kept + [f"... {len(value) - 3} more"] if len(value) > 3 else kept
    if isinstance(value, dict):
        return {k: shorten(v, depth + 1) for k, v in value.items()}
    if isinstance(value, str) and len(value) > 140:
        return value[:137] + "..."
    return value


@contextlib.contextmanager
def scratch_environment(work: Path):
    """Point the programs at a scratch folder, switch the simulator off and drop every key-like variable, then restore."""
    saved = dict(os.environ)
    for name in list(os.environ):
        if name.startswith(("LLM_", "EMBEDDINGS_", "LANGFUSE_")):
            del os.environ[name]
    os.environ.update(RCA_DATA_DIR=str(work / "data"), RCA_SIMULATOR="0", RCA_DEMO_MODE="1", RCA_DISPLAY_TZ="UTC")
    (work / "data").mkdir(parents=True, exist_ok=True)
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(saved)


class Recorder:
    def __init__(self, service: str, client):
        self.service, self.client, self.items = service, client, []

    def call(self, method, path, *, template=None, label="", replayable=True, headers=None, body=None, client=None, note=""):
        response = (client or self.client).request(method, path, headers=headers or None, json=body)
        kind = response.headers.get("content-type", "").split(";")[0]
        if kind == "application/json":
            shown = shorten(response.json())
        else:
            shown = f"({kind or 'no body'}, {len(response.content)} bytes)"
        self.items.append(
            {
                "service": self.service,
                "method": method,
                "template": template or path,
                "path": path,
                "label": label,
                "headers": headers or {},
                "body": body,
                "status": response.status_code,
                "content_type": kind,
                "response": shown,
                "replayable": replayable,
                "note": note,
            }
        )
        return response


def capture(work: Path, catalog: Path | None = None, history: bool = True) -> dict:
    """Run the shop and the investigator in this process on `work` and record real calls. `catalog` skips the 8-second build."""
    import shutil

    with scratch_environment(work):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from rca import backfill
        from rca.console.app import app as investigator_app
        from rca.core.spec import get_spec, load_spec
        from rca.remediation.api import build_router
        from rca.remediation.approval import Remediator, ShopTarget, approval_phrase, undo_phrase
        from rca.remediation.audit import AuditLog
        from rca.remediation.plan import propose
        from rca.shop.app import app as shop_app
        from rca.shop.catalog import build_catalog
        from rca.shop.storefront import DEMO_USER

        data = work / "data"
        if catalog:
            shutil.copy(catalog, data / "catalog.db")
        else:
            build_catalog(load_spec(), data / "catalog.db")
        if history:
            backfill.run(data, days=7, out=lambda *_: None)
        from rca.core.clock import RealClock

        out: list[dict] = []
        with TestClient(shop_app) as shop, TestClient(shop_app) as stranger, TestClient(investigator_app) as inv:
            s = Recorder("shop", shop)
            s.call("GET", "/healthz", label="health")
            s.call("GET", "/", label="home page")
            s.call("GET", "/operator/incidents", label="the checklist")
            s.call("GET", "/operator/preview/CL-01", template="/operator/preview/{label}", label="what CL-01 would change")
            s.call("GET", "/operator/preview/NOPE", template="/operator/preview/{label}", label="unknown incident")
            s.call("GET", "/operator/markers", label="demo mode, nothing injected yet")
            os.environ["RCA_DEMO_MODE"] = "0"
            s.call("GET", "/operator/markers", label="outside demo mode")
            os.environ["RCA_DEMO_MODE"] = "1"
            s.call("POST", "/operator/inject", body={"incident": "CL-01"}, label="inject the ranker incident")
            s.call("POST", "/operator/inject", body={"incident": "CL-02"}, label="a second one while CL-01 is open")
            s.call("POST", "/operator/inject", body={"incident": "NOPE"}, label="unknown incident")
            s.call("GET", "/operator/markers", label="demo mode, after the injection")
            s.call("POST", "/operator/simulator/pause", body={"paused": True}, label="simulator is off in this capture")

            # the human-approval routes, over the real admin routes of this shop (state: ranker v42 after the injection)
            plan = propose(
                {
                    "incident_id": "INC-1",
                    "outcome": "ranking",
                    "incomplete": False,
                    "retest": {"status": "confirmed"},
                    "claims": {"C1": {"evidence_id": "E1"}},
                    "causes": [{"cause": "ranking", "level": "High", "claim_ids": ["C1"]}],
                },
                get_spec(),
                fingerprint={"ranker_version": "v42"},
                verified_active={"ranking": True},
                targets={"ranking": {"target": "ranker v42 to v41", "params": {"expected_current": "v42", "to_version": "v41"}}},
            )
            remediator = Remediator(
                AuditLog(work / "audit.db", RealClock()),
                ShopTarget("http://127.0.0.1", http=shop),
                lambda: {"ranker_version": "v42"},
            )
            remediator.record_proposal(plan)
            approval_app = FastAPI()
            approval_app.include_router(build_router(remediator, lambda iid: plan if iid == "INV-1" else None))
            with TestClient(approval_app) as approval:
                r = Recorder("remediation", approval)
                base = "/api/investigations/INV-1"
                tmpl = "/api/investigations/{investigation_id}"
                r.call("GET", f"{base}/plan", template=f"{tmpl}/plan", label="a proposed plan")
                r.call("GET", "/api/investigations/NOPE/plan", template=f"{tmpl}/plan", label="no plan for this investigation")
                r.call(
                    "POST",
                    f"{base}/approve",
                    template=f"{tmpl}/approve",
                    body={"approver": "Asha", "typed": "yes"},
                    label="wrong phrase is refused",
                )
                r.call("POST", f"{base}/execute", template=f"{tmpl}/execute", label="execute without approval is refused")
                r.call(
                    "POST",
                    f"{base}/approve",
                    template=f"{tmpl}/approve",
                    body={"approver": "Asha", "typed": approval_phrase(plan)},
                    label="approved with the typed phrase",
                )
                r.call("POST", f"{base}/execute", template=f"{tmpl}/execute", label="executed on the demo shop")
                r.call(
                    "POST",
                    f"{base}/undo",
                    template=f"{tmpl}/undo",
                    body={"approver": "Asha", "typed": undo_phrase(plan)},
                    label="undone with the typed undo phrase",
                )
                out += r.items

            key = {"Idempotency-Key": "doc-example-1"}
            rollback = {"approver": "Asha", "to_version": "v41", "expected_current": "v42"}
            s.call("POST", "/admin/ranker/rollback", body=rollback, label="no Idempotency-Key")
            s.call(
                "POST",
                "/admin/ranker/rollback",
                headers=key,
                body={**rollback, "expected_current": "v99"},
                label="the shop has changed since the plan was made",
            )
            s.call("POST", "/admin/ranker/rollback", headers=key, body=rollback, label="applied")
            s.call("POST", "/admin/ranker/rollback", headers=key, body=rollback, label="the same key again: the stored answer")
            s.call(
                "POST",
                "/admin/ranker/rollback",
                headers=key,
                body={**rollback, "to_version": "v40"},
                label="the same key for a different request",
            )
            s.call(
                "POST",
                "/admin/ranker/reapply",
                headers={"Idempotency-Key": "doc-example-2"},
                body={"approver": "Asha", "to_version": "v42", "expected_current": "v41"},
                label="undo: put v42 back",
            )
            s.call(
                "POST",
                "/admin/inventory/resync",
                headers={"Idempotency-Key": "doc-example-3"},
                body={"approver": "Asha", "categories": ["apparel"]},
                label="feed re-sync (no expected_current)",
            )
            s.call("POST", "/operator/reset", label="reset the shop to its baseline")

            hits = s.call(
                "POST", "/shop/search", body={"session_id": "doc-session-1", "query_id": 1, "device": "web"}, label="search"
            ).json()["hits"]
            product = hits[0]["product_id"]
            shopper = {"session_id": "doc-session-1", "query_id": 1, "product_id": product, "position": 1, "device": "web"}
            s.call(
                "POST",
                "/shop/search",
                body={"session_id": "doc-session-1", "query_id": 99999999, "device": "web"},
                label="unknown query",
            )
            s.call("POST", "/shop/click", body=shopper, label="click")
            s.call("POST", "/shop/cart", body=shopper, label="add to cart")
            s.call("POST", "/shop/promo", body={"session_id": "doc-session-1", "code": "NOPE"}, label="invalid promo code")
            s.call("POST", "/shop/checkout", body={"session_id": "doc-session-1"}, label="checkout")
            s.call("POST", "/shop/pay", body={"session_id": "doc-session-1"}, label="pay")
            s.call("POST", "/shop/pay", body={"session_id": "doc-session-empty"}, label="pay with an empty cart")
            s.call("GET", "/store", label="the storefront page (sets the visit cookie)")
            s.call("GET", f"/store/product/{product}", template="/store/product/{product_id}", label="a product page")
            event = {"type": "click", "query_id": 1, "product_id": product, "position": 1, "source": DEMO_USER}
            s.call("POST", "/shop/event", body=event, label="a click from the storefront page")
            s.call("POST", "/shop/event", body=event, client=stranger, label="no visit cookie")
            s.call("GET", "/shop/funnel/live", label="the live funnel the storefront shows")
            out = s.items + out

            i = Recorder("investigator", inv)
            i.call("GET", "/healthz", label="health")
            i.call("GET", "/", label="home page")
            i.call("GET", "/api/monitors", replayable=False, label="the monitors", note="status text depends on the history held")
            i.call("GET", "/api/incidents", label="no incident yet")
            i.call("GET", "/api/events", label="no event yet")
            i.call("GET", "/api/incidents/1", template="/api/incidents/{incident_id}", label="unknown incident")
            i.call("POST", "/api/reports", body={"name": "A", "noticed": "x"}, label="a form with mistakes (nothing is created)")
            if history:
                from datetime import timedelta

                now = RealClock().now()
                started = (now - timedelta(minutes=45)).replace(microsecond=0, tzinfo=None).isoformat()
                form = {
                    "name": "Asha",
                    "category": "all",
                    "device": "all",
                    "query": "all",
                    "started_at": started,
                    "noticed": "fewer add-to-carts",
                    "idempotency_key": "doc-report-1",
                }
                i.call(
                    "POST",
                    "/api/reports",
                    body=form,
                    replayable=False,
                    label="a human report: a new incident",
                    note="needs a week of history and a start time within 24 hours of now",
                )
                i.call("POST", "/api/reports", body=form, replayable=False, label="the same key again: a duplicate")
                i.call("GET", "/api/incidents", replayable=False, label="the incident list after the report")
                i.call("GET", "/api/incidents/1", template="/api/incidents/{incident_id}", replayable=False, label="one incident")
                i.call("GET", "/api/events", replayable=False, label="the event log")
            i.call("GET", "/api/investigations", label="no investigation yet")
            i.call("GET", "/api/investigations/NOPE", template="/api/investigations/{investigation_id}", label="unknown")
            i.call("GET", "/investigations", label="the HTML list")
            i.call("GET", "/investigations/NOPE", template="/investigations/{investigation_id}", label="unknown")
            i.call("GET", "/events/investigation/NOPE", template="/events/investigation/{investigation_id}", label="unknown")
            out += i.items
        return {
            "about": "Real responses captured from the programs running in-process on a scratch folder with synthetic data. "
            "Lists are cut to three items and long text to 140 characters. Times and ids change on every capture.",
            "history_included": history,
            "examples": out,
        }


# ---------------------------------------------------------------------------------------------------------------- render
BASES = {"shop": "http://127.0.0.1:8100", "investigator": "http://127.0.0.1:8200", "remediation": "http://127.0.0.1:8200"}
TITLES = {
    "shop": "The shop (the world program, port 8100)",
    "investigator": "The investigator (port 8200)",
    "remediation": "The approval routes (library router in `src/rca/remediation/api.py`)",
}
METHODS = ("get", "post", "put", "delete", "patch")


def _resolve(schema: dict, document: dict) -> dict:
    ref = schema.get("$ref")
    if ref:
        node = document
        for part in ref.lstrip("#/").split("/"):
            node = node[part]
        return node
    return schema


def _type_of(schema: dict, document: dict) -> str:
    schema = _resolve(schema, document)
    for key in ("anyOf", "oneOf"):
        if key in schema:
            parts = [_type_of(x, document) for x in schema[key]]
            return " or ".join(p for p in parts if p != "null") + (" (may be null)" if "null" in parts else "")
    kind = schema.get("type", "object")
    if "enum" in schema:
        return "one of " + ", ".join(f"`{v}`" for v in schema["enum"])
    if kind == "array":
        return f"list of {_type_of(schema.get('items', {}), document)}"
    extra = []
    for key, text in (
        ("minLength", "min length {}"),
        ("maxLength", "max length {}"),
        ("minimum", ">= {}"),
        ("maximum", "<= {}"),
        ("pattern", "pattern `{}`"),
    ):
        if key in schema:
            extra.append(text.format(schema[key]))
    return kind + (f" ({', '.join(extra)})" if extra else "")


def _body_fields(operation: dict, document: dict) -> list[tuple[str, str, bool]]:
    body = operation.get("requestBody", {}).get("content", {}).get("application/json", {}).get("schema")
    if not body:
        return []
    schema = _resolve(body, document)
    required = set(schema.get("required", []))
    return [(n, _type_of(p, document), n in required) for n, p in schema.get("properties", {}).items()]


def _curl(example: dict, base: str) -> str:
    parts = [f"curl -s -X {example['method']} {base}{example['path']}"]
    for name, value in example["headers"].items():
        parts.append(f"-H '{name}: {value}'")
    if example["body"] is not None:
        parts.append("-H 'Content-Type: application/json'")
        parts.append("-d '" + json.dumps(example["body"], separators=(",", ":")) + "'")
    return " ".join(parts)


def _response(example: dict) -> str:
    body = example["response"]
    text = json.dumps(body, indent=2, ensure_ascii=False) if not isinstance(body, str) else body
    return f"HTTP {example['status']}\n{text}"


def _route(service: str, method: str, path: str, operation: dict, document: dict, meta: dict, examples: list[dict]) -> list[str]:
    lines = [f"#### `{method} {path}`", "", meta["purpose"], "", f"**Who may call it:** {meta['who']}", ""]
    params = operation.get("parameters", [])
    fields = _body_fields(operation, document)
    if params or fields:
        lines += ["| Name | Where | Type | Required |", "|---|---|---|---|"]
        for prm in params:
            required = "yes" if prm.get("required") else "no"
            lines.append(f"| `{prm['name']}` | {prm['in']} | {_type_of(prm['schema'], document)} | {required} |")
        for name, kind, req in fields:
            lines.append(f"| `{name}` | JSON body | {kind} | {'yes' if req else 'no'} |")
        lines.append("")
    if meta.get("body_note"):
        lines += [meta["body_note"], ""]
    for ex in examples:
        shown = f"Example: {ex['label']}" + (f" ({ex['note']})" if ex["note"] else "")
        lines += [shown, "", "```bash", _curl(ex, BASES[service]), "```", "", "```text", _response(ex), "```", ""]
    if meta["errors"]:
        lines += ["| Status | Meaning |", "|---|---|"] + [f"| {code} | {text} |" for code, text in meta["errors"]] + [""]
    if meta.get("note"):
        lines += [meta["note"], ""]
    return lines


def render(openapis: dict, captured: dict, descriptions: dict) -> str:
    out = [descriptions["header"].rstrip(), ""]
    out += ["## Contents", "", "| Service | Method and path | Who may call | Purpose |", "|---|---|---|---|"]
    order: dict[str, list[tuple[str, str, str]]] = {}
    for service, document in openapis.items():
        grouped = {}
        for path, item in document["paths"].items():
            for method in METHODS:
                if method in item:
                    key = f"{service} {method.upper()} {path}"
                    grouped.setdefault(descriptions["routes"][key]["group"], []).append((method.upper(), path, key))
        order[service] = [(g, m, p, k) for g in descriptions["groups"][service] for m, p, k in grouped.get(g, [])]
        for _, method, path, key in order[service]:
            meta = descriptions["routes"][key]
            out.append(f"| {service} | `{method} {path}` | {meta['who_short']} | {meta['purpose_short']} |")
    out.append("")
    for service, document in openapis.items():
        out += [f"## {TITLES[service]}", "", descriptions["service_intro"][service].rstrip(), ""]
        current = None
        for group, method, path, key in order[service]:
            if group != current:
                out += [f"### {group}", "", descriptions["groups"][service][group].rstrip(), ""]
                current = group
            operation = document["paths"][path][method.lower()]
            examples = [
                e for e in captured["examples"] if e["service"] == service and e["method"] == method and e["template"] == path
            ]
            out += _route(service, method, path, operation, document, descriptions["routes"][key], examples)
    out += [descriptions["unserved"].rstrip(), "", "## The Python modules", "", descriptions["modules_intro"].rstrip(), ""]
    out += ["| Package | What it does | Entry points |", "|---|---|---|"]
    for mod in descriptions["modules"]:
        entries = "; ".join(f"`{e}`" for e in mod["entry_points"])
        out.append(f"| `{mod['package']}` | {mod['purpose']} | {entries} |")
    out += ["", descriptions["footer"].rstrip(), ""]
    return "\n".join(out)


# ---------------------------------------------------------------------------------------------------------------- commands
def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def render_page() -> str:
    openapis = {name: load(path) for name, path in OPENAPI_FILES.items()}
    return render(openapis, load(EXAMPLES), load(DESCRIPTIONS))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--export", action="store_true", help="rewrite docs/api/*.openapi.json from the code")
    parser.add_argument("--capture", action="store_true", help="rewrite docs/api/examples.json from a scratch run (about 40 s)")
    parser.add_argument("--check", action="store_true", help="exit 1 when docs/API.md differs from the render")
    args = parser.parse_args(argv)
    if args.export:
        for name, document in export_openapi().items():
            OPENAPI_FILES[name].write_text(dumps(document), encoding="utf-8")
            print(f"wrote {OPENAPI_FILES[name].relative_to(ROOT)}")
    if args.capture:
        with tempfile.TemporaryDirectory() as work:
            EXAMPLES.write_text(dumps(capture(Path(work))), encoding="utf-8")
        print(f"wrote {EXAMPLES.relative_to(ROOT)}")
    page = render_page()
    if args.check:
        same = PAGE.is_file() and PAGE.read_text(encoding="utf-8") == page
        print("docs/API.md is up to date" if same else "docs/API.md is stale: run tools/render_api_docs.py")
        return 0 if same else 1
    PAGE.write_text(page, encoding="utf-8")
    print(f"wrote {PAGE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
