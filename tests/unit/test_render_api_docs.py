"""tools/render_api_docs.py: the committed OpenAPI files equal the code, the page equals its render, every route is described,
and the captured example calls still return the recorded status codes."""

import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("render_api_docs", ROOT / "tools" / "render_api_docs.py")
tool = importlib.util.module_from_spec(spec)
sys.modules["render_api_docs"] = tool
spec.loader.exec_module(tool)

METHODS = ("get", "post", "put", "delete", "patch")


def committed(name):
    return json.loads((ROOT / "docs" / "api" / name).read_text(encoding="utf-8"))


def test_committed_openapi_equals_what_the_code_produces_now():
    now = tool.export_openapi()
    for name, path in tool.OPENAPI_FILES.items():
        assert path.read_text(encoding="utf-8") == tool.dumps(now[name]), (
            f"{path.name} is stale: run tools/render_api_docs.py --export"
        )


def test_the_page_equals_the_render_and_rendering_is_stable():
    page = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    assert tool.render_page() == page, "docs/API.md is stale: run tools/render_api_docs.py"
    assert tool.render_page() == tool.render_page()


def test_every_route_is_described_and_no_description_is_stale():
    descriptions = committed("descriptions.json")["routes"]
    routes = {
        f"{service} {method.upper()} {path}"
        for service, name in (
            ("shop", "shop.openapi.json"),
            ("investigator", "investigator.openapi.json"),
            ("remediation", "remediation.openapi.json"),
        )
        for path, item in committed(name)["paths"].items()
        for method in METHODS
        if method in item
    }
    assert routes == set(descriptions)
    for key, meta in descriptions.items():
        assert meta["purpose"] and meta["who"] and meta["group"], key


def test_every_route_is_in_the_page_with_its_who_may_call_line():
    page = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    for key in committed("descriptions.json")["routes"]:
        _, method, path = key.split(" ", 2)
        assert f"#### `{method} {path}`" in page, key
    assert page.count("**Who may call it:**") == len(committed("descriptions.json")["routes"])


def test_the_operator_markers_route_is_flagged_as_demo_only_and_never_for_the_investigator():
    text = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    section = text.split("#### `GET /operator/markers`", 1)[1].split("###", 1)[0]
    assert "Demo mode only" in section and "Never the investigator" in section


def test_modules_overview_names_files_and_symbols_that_exist():
    packages = {m["package"] for m in committed("descriptions.json")["modules"]}
    assert packages >= {f"rca.{n}" for n in ("agent", "tools", "llm", "rag", "harness", "safety", "remediation", "obs", "ui")}
    for module in committed("descriptions.json")["modules"]:
        for entry in module["entry_points"]:
            file_part = entry.split(" ", 1)[0]
            path, _, symbol = file_part.partition(":")
            assert (ROOT / path).is_file(), entry
            if symbol:
                source = (ROOT / path).read_text(encoding="utf-8")
                assert re.search(rf"^(?:async )?(?:def|class) {symbol}\b|^{symbol}\b", source, flags=re.MULTILINE), entry


def test_examples_hold_no_key_shaped_text():
    text = (ROOT / "docs" / "api" / "examples.json").read_text(encoding="utf-8")
    assert not re.search(r"sk-[A-Za-z0-9_-]{8,}|Bearer\s+[A-Za-z0-9._-]{8,}|-----BEGIN", text)


def test_captured_examples_still_return_the_recorded_status_codes(tmp_path, real_catalog_path):
    """The examples really run: the deterministic ones are replayed on a scratch folder and must answer as recorded."""
    fresh = tool.capture(tmp_path / "work", catalog=real_catalog_path, history=False)
    recorded = [e for e in committed("examples.json")["examples"] if e["replayable"]]
    replayed = [e for e in fresh["examples"] if e["replayable"]]
    key = lambda e: (e["service"], e["method"], e["path"], e["label"], e["status"])  # noqa: E731
    assert [key(e) for e in replayed] == [key(e) for e in recorded]
