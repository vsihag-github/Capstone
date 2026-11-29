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
