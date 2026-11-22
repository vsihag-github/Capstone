"""Shared test fixtures (plan step 0). Later steps add to these: step 7 completes fake_llm, step 9 completes fake_admin."""

import json
import os
import socket
import threading
import time
from collections import Counter
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

from rca.core.clock import FakeClock

ROOT = Path(__file__).resolve().parents[1]
AXE_JS = ROOT / "ui" / "node_modules" / "axe-core" / "axe.min.js"
TEST_FOLDERS = ("unit", "integration", "edge", "browser", "meta")


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture
def free_ports():
    """`free_ports()` returns a port nothing is listening on right now."""
    return free_port


# --------------------------------------------------------------------------- results file for the pipeline map (step 10)
_counts: dict[str, Counter] = {folder: Counter() for folder in TEST_FOLDERS}


def pytest_runtest_logreport(report):
    parts = report.nodeid.split("/")
    folder = parts[1] if len(parts) > 2 and parts[0] == "tests" else None
    if folder not in _counts:
        return
    if report.when == "call":
        _counts[folder]["passed" if report.passed else "failed"] += 1
    elif report.when == "setup" and report.skipped:
        _counts[folder]["skipped"] += 1
    elif report.when in ("setup", "teardown") and report.failed:
        _counts[folder]["failed"] += 1


def pytest_sessionfinish(session):
    data_dir = Path(os.environ.get("RCA_DATA_DIR") or ROOT / "data")
    data_dir.mkdir(parents=True, exist_ok=True)
    summary = {folder: {k: counter[k] for k in ("passed", "failed", "skipped")} for folder, counter in _counts.items()}
    payload = {"generated_at": datetime.now(UTC).isoformat(timespec="seconds"), "by_folder": summary}
    (data_dir / "test-results.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------- simple fixtures
@pytest.fixture
def tmp_data_dir(tmp_path):
    """A clean data folder."""
    path = tmp_path / "data"
    path.mkdir()
    return path


@pytest.fixture
def fake_clock():
    return FakeClock()


@pytest.fixture(autouse=True)
def _release_rca_log_files():
    """Apps and tests may set up the `rca` logger; close its handlers so no test leaks an open file into the next."""
    yield
    import logging

    logger = logging.getLogger("rca")
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()


# --------------------------------------------------------------------------- catalogs (built once per test session)
SMALL_CATALOG = {
    "products": 1500,
    "products_per_category": 300,
    "distinct_queries": 500,
    "queries_head": 15,
    "queries_torso": 85,
    "queries_tail": 400,
    "candidates_per_query": 50,
}


def small_spec(**changes):
    """The real spec with a much smaller catalog, so a build takes about a second."""
    from rca.core.spec import load_spec

    spec = load_spec()
    shop_catalog = spec.shop.catalog.model_copy(update={**SMALL_CATALOG, **changes})
    return spec.model_copy(update={"shop": spec.shop.model_copy(update={"catalog": shop_catalog})})


@pytest.fixture
def make_small_spec():
    return small_spec


@pytest.fixture(scope="session")
def small_catalog_path(tmp_path_factory):
    from rca.shop.catalog import build_catalog

    path = tmp_path_factory.mktemp("small-catalog") / "catalog.db"
    build_catalog(small_spec(), path)
    return path


@pytest.fixture(scope="session")
def real_catalog_path(tmp_path_factory):
    from rca.core.spec import load_spec
    from rca.shop.catalog import build_catalog

    path = tmp_path_factory.mktemp("real-catalog") / "catalog.db"
    build_catalog(load_spec(), path)
    return path


@pytest.fixture(scope="session")
def synthetic_history(tmp_path_factory):
    """Eight fault-free days of synthetic telemetry (binomial counts from the specification's own rates), from 2026-01-01: the
    fast stand-in for a real history. Never written to; tests copy it. (If a change to the generator ever makes it raise a stray
    alarm, change the seed here: the detector is tuned to about one false alarm a week across all fourteen monitors.)"""
    from rca.core.spec import load_spec
    from telemetry_fixture import make_history

    return make_history(tmp_path_factory.mktemp("synthetic") / "history.db", load_spec(), days=8, seed=11)


@pytest.fixture(autouse=True)
def _no_incident_service_left_in_the_app():
    """A test that installs an incident service in the investigator app must not leave it for the next one."""
    yield
    import sys

    module = sys.modules.get("rca.console.app")
    if module is not None:
        module.app.state.incidents = None


@pytest.fixture(scope="session")
def real_history_folder(tmp_path_factory, real_catalog_path):
    """A data folder with twelve fault-free days of real simulated telemetry, ending at the fake clock's start (2026-01-01 00:00).

    Made once for the whole session (about half a minute) and never written to afterwards: tests read it, or copy from it."""
    import shutil

    from rca import backfill

    folder = tmp_path_factory.mktemp("real-history")
    shutil.copy(real_catalog_path, folder / "catalog.db")
    assert backfill.run(folder, days=12, clock=FakeClock(), out=lambda *_: None) == 0
    return folder


@pytest.fixture
def world(tmp_path, small_catalog_path, fake_clock):
    """A fresh shop on the small catalog, with a fake clock."""
    from rca.core.spec import load_spec
    from rca.shop.world import World

    shop = World(tmp_path / "data", load_spec(), fake_clock, small_catalog_path)
    yield shop
    shop.close()


@pytest.fixture
def truth(tmp_path):
    from rca.truth.store import TruthStore

    store = TruthStore(tmp_path / "truth.db")
    yield store
    store.close()


@pytest.fixture
def operator(world, truth):
    from rca.shop.operator import Operator

    return Operator(world, truth)


# --------------------------------------------------------------------------- stand-in HTTP servers
class ScriptedServer:
    """A tiny local HTTP server that records every request and answers from a script (then from a default)."""

    def __init__(self, default_body: dict):
        self.default_body = default_body
        self.calls: list[dict] = []
        self._script: list[tuple[int, dict]] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def _serve(self):
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length).decode() if length else ""
                try:
                    body = json.loads(raw) if raw else None
                except ValueError:
                    body = raw
                outer.calls.append({"method": self.command, "path": self.path, "headers": dict(self.headers), "body": body})
                status, payload = outer._script.pop(0) if outer._script else (200, outer.default_body)
                data = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PUT = do_DELETE = _serve

            def log_message(self, *args):
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def script(self, *responses: tuple[int, dict]) -> None:
        """Queue (status, body) answers, used in order before the default answer."""
        self._script.extend(responses)

    def fail_next(self, status: int = 500, body: dict | None = None, times: int = 1) -> None:
        self.script(*[(status, body or {"error": "scripted failure"})] * times)

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()


class FakeLLM(ScriptedServer):
    """Imitates the model endpoint's /chat/completions. Step 7 adds the 429, timeout and bad-output behaviours."""

    def __init__(self):
        super().__init__(self.completion("{}"))

    @staticmethod
    def completion(content: str) -> dict:
        return {
            "id": "fake",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1},
        }

    def reply(self, content: str, status: int = 200) -> None:
        self.script((status, self.completion(content)))


@pytest.fixture
def fake_llm():
    server = FakeLLM()
    yield server
    server.close()


@pytest.fixture
def fake_admin():
    """A stand-in for the shop's admin API that can fail on demand (`fake_admin.fail_next()`). Step 9 completes it."""
    server = ScriptedServer({"ok": True})
    yield server
    server.close()


# --------------------------------------------------------------------------- the apps, in threads, for browser tests
def _start_servers(apps):
    import uvicorn

    servers = []
    for app in apps:
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=free_port(), log_level="warning"))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        servers.append((server, thread))
    deadline = time.monotonic() + 15
    while not all(server.started for server, _ in servers) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert all(server.started for server, _ in servers), "the apps did not start"
    return servers


def _stop_servers(servers):
    for server, thread in servers:
        server.should_exit = True
        thread.join(timeout=10)


@pytest.fixture(scope="session")
def app_server(tmp_path_factory):
    from rca.console.app import app as investigator_app
    from rca.shop.app import app as world_app

    patch = pytest.MonkeyPatch()
    for name in ("LLM_API_KEY", "LLM_BASE_URL"):
        patch.delenv(name, raising=False)  # the no-model banner is part of what browser tests look at
    patch.setenv("RCA_DATA_DIR", str(tmp_path_factory.mktemp("app-data")))
    servers = _start_servers([world_app, investigator_app])
    ports = [server.config.port for server, _ in servers]
    yield SimpleNamespace(world_url=f"http://127.0.0.1:{ports[0]}", investigator_url=f"http://127.0.0.1:{ports[1]}")
    _stop_servers(servers)
    patch.undo()


@pytest.fixture(scope="session")
def shop_server(tmp_path_factory, small_catalog_path):
    """The world app alone, running on a catalog (the small one), so the storefront has a shop behind it."""
    import shutil

    from rca.shop.app import app as world_app

    data = tmp_path_factory.mktemp("shop-data")
    shutil.copy(small_catalog_path, data / "catalog.db")
    patch = pytest.MonkeyPatch()
    patch.setenv("RCA_DATA_DIR", str(data))
    patch.delenv("RCA_DEMO_MODE", raising=False)
    patch.setenv("RCA_SIMULATOR", "0")
    servers = _start_servers([world_app])
    yield SimpleNamespace(url=f"http://127.0.0.1:{servers[0][0].config.port}", state=world_app.state)
    _stop_servers(servers)
    patch.undo()


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """An empty data folder the settings point at."""
    monkeypatch.setenv("RCA_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("RCA_DEMO_MODE", raising=False)
    monkeypatch.setenv("RCA_SIMULATOR", "0")  # no shoppers unless a test starts them
    return tmp_path / "data"


@pytest.fixture
def shop(data_dir, small_catalog_path):
    """The world app, started in-process (lifespan included) on a data folder that has the small catalog."""
    import shutil

    from fastapi.testclient import TestClient

    from rca.shop.app import app

    data_dir.mkdir(parents=True)
    shutil.copy(small_catalog_path, data_dir / "catalog.db")
    with TestClient(app) as client:
        yield client


# --------------------------------------------------------------------------- browser tests (Playwright) and axe
def _cached_chromium() -> str | None:
    """The plan's watch-out: a newer Playwright may want a browser build that is not installed; use one that is cached."""
    override = os.environ.get("RCA_CHROMIUM")
    if override:
        return override
    roots = [Path.home() / "Library" / "Caches" / "ms-playwright", Path.home() / ".cache" / "ms-playwright"]
    for root in roots:
        found = sorted(root.glob("chromium_headless_shell-*/*/chrome-headless-shell"))
        if found:
            return str(found[-1])
    return None


@pytest.fixture
def browser():
    """One browser per test, on purpose. Playwright's sync API keeps an event loop running in this thread while it is open,
    and a session-wide browser made every async test that ran after the first browser test fail ("cannot be called from
    a running event loop"). Closing it after each test keeps the tests independent of their order."""
    from playwright.sync_api import Error, sync_playwright

    with sync_playwright() as playwright:
        try:
            instance = playwright.chromium.launch()
        except Error:
            executable = _cached_chromium()
            if not executable:
                pytest.skip("no Chromium available: run `playwright install chromium` or set RCA_CHROMIUM")
            instance = playwright.chromium.launch(executable_path=executable)
        yield instance
        instance.close()


@pytest.fixture
def page(browser):
    context = browser.new_context(viewport={"width": 1280, "height": 900})
    page = context.new_page()
    yield page
    context.close()


@pytest.fixture
def run_axe():
    """`run_axe(page)` injects axe-core and fails on any serious or critical accessibility violation."""

    def check(page, selector: str | None = None) -> list[dict]:
        assert AXE_JS.exists(), "axe-core is missing: run `npm install` in ui/"
        page.add_script_tag(path=str(AXE_JS))
        options = {"runOnly": {"type": "tag", "values": ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]}}
        results = page.evaluate("([ctx, opts]) => axe.run(ctx || document, opts)", [selector, options])
        serious = [v for v in results["violations"] if v["impact"] in ("serious", "critical")]
        assert not serious, "accessibility violations:\n" + "\n".join(
            f"- {v['id']} ({v['impact']}): {v['help']} -> {[n['target'] for n in v['nodes']][:3]}" for v in serious
        )
        return results["violations"]

    return check


@pytest.fixture(autouse=True)
def _tests_never_call_the_hosted_embeddings_service(monkeypatch):
    """A developer's .env may configure the upGrad service; tests must stay offline and deterministic whatever it holds."""
    monkeypatch.setenv("RCA_EMBEDDER", "local")
    for name in ("EMBEDDINGS_BASE_URL", "EMBEDDINGS_API_KEY", "EMBEDDINGS_CA_CERT"):
        monkeypatch.delenv(name, raising=False)
