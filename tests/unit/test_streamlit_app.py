"""The Streamlit viewer renders every page against an empty data folder and one investigation (offline, read-only)."""

from pathlib import Path

import pytest

streamlit_testing = pytest.importorskip("streamlit.testing.v1")

APP = Path(__file__).resolve().parents[2] / "src" / "rca" / "ui" / "streamlit_app.py"


def test_every_page_renders_and_the_database_is_only_read(tmp_path, monkeypatch):
    from rca.agent.store import InvestigationStore

    monkeypatch.setenv("RCA_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("INVESTIGATOR_URL", "http://127.0.0.1:9")  # nothing listens: the pages must say so, not crash
    page = streamlit_testing.AppTest.from_file(str(APP), default_timeout=30)
    page.run()
    assert not page.exception and page.warning  # incidents: the investigator did not answer
    page.sidebar.radio[0].set_value("Investigations").run()
    assert not page.exception and page.info  # no database yet
    store = InvestigationStore(tmp_path / "investigator.db")
    assert store.start("INV-1", "item-1")
    before = (tmp_path / "investigator.db").stat().st_mtime_ns
    page.run()
    assert not page.exception and page.selectbox[0].options == ["INV-1"]
    page.sidebar.radio[0].set_value("Monitors").run()
    assert not page.exception
    assert (tmp_path / "investigator.db").stat().st_mtime_ns == before


def test_the_viewer_asks_for_routes_the_investigator_really_serves():
    """A wrong path made the live viewer show a 404 while the offline test passed; tie the paths to the real router."""
    import importlib.util

    from rca.console import incident_api

    spec = importlib.util.spec_from_file_location("streamlit_app_paths", APP)
    paths = {route.path for route in incident_api.router.routes}
    source = APP.read_text(encoding="utf-8")
    for needed in ("/api/incidents", "/api/monitors"):
        assert needed in paths, f"the investigator no longer serves {needed}"
        assert f'"{needed}"' in source, f"the viewer does not request {needed}"
    assert spec is not None


def test_browser_links_never_use_the_private_docker_name(tmp_path, monkeypatch):
    """The sidebar link to the investigator once pointed at http://investigator:8200, which only containers can resolve."""
    monkeypatch.setenv("RCA_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("INVESTIGATOR_URL", "http://investigator:8200")  # what Docker sets for the container
    monkeypatch.delenv("INVESTIGATOR_PUBLIC_URL", raising=False)
    monkeypatch.delenv("SHOP_PUBLIC_URL", raising=False)
    page = streamlit_testing.AppTest.from_file(str(APP), default_timeout=30)
    page.run()
    import re

    targets = re.findall(r"\]\(([^)]+)\)", " ".join(block.value for block in page.sidebar.markdown))
    assert "http://127.0.0.1:8200/investigations" in targets and "http://127.0.0.1:8100/store" in targets
    assert not any("investigator:8200" in target for target in targets)  # shown as plain text at most, never as a link
    assert page.sidebar.radio[0].options[0] == "Start here"
    assert any("Start here" in block.value for block in page.subheader)
    page.sidebar.radio[0].set_value("Incidents").run()
    assert not page.exception
