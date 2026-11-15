"""Both programs answer /healthz, say which program they are, end with the footer, and never need a model key."""

import pytest
from fastapi.testclient import TestClient

from rca.console.app import app as investigator_app
from rca.core.constants import FOOTER_TEXT
from rca.core.web import make_templates
from rca.shop.app import app as world_app

APPS = [("world", world_app), ("investigator", investigator_app)]


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch, tmp_data_dir):
    for name in ("LLM_API_KEY", "LLM_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("RCA_DATA_DIR", str(tmp_data_dir))


@pytest.mark.parametrize("program,app", APPS)
def test_healthz_names_the_program(program, app):
    with TestClient(app) as client:
        response = client.get("/healthz")
    assert response.status_code == 200 and response.json() == {"status": "ok", "program": program}


@pytest.mark.parametrize("program,app", APPS)
def test_home_page_says_which_program_and_ends_with_the_footer(program, app):
    with TestClient(app) as client:
        html = client.get("/").text
    assert f"program: {program}" in html
    assert html.index(FOOTER_TEXT) > html.index("</main>")  # the footer closes the page
    assert 'lang="en"' in html and 'data-theme="night"' in html


@pytest.mark.parametrize("program,app", APPS)
def test_no_page_reaches_for_a_cdn(program, app):
    with TestClient(app) as client:
        html = client.get("/").text
    assert 'src="http' not in html and 'href="http' not in html


@pytest.mark.parametrize("program,app", APPS)
def test_the_api_docs_pages_are_off_because_they_load_from_a_cdn(program, app):
    with TestClient(app) as client:
        assert client.get("/docs").status_code == 404 and client.get("/redoc").status_code == 404


def test_the_investigator_shows_the_no_model_banner_and_still_works():
    with TestClient(investigator_app) as client:
        response = client.get("/")
    assert response.status_code == 200
    assert "No AI explanation available" in response.text
    assert "LLM_API_KEY and LLM_BASE_URL" in response.text


def test_the_banner_disappears_once_the_model_is_configured(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.setenv("LLM_BASE_URL", "https://host/v1")
    with TestClient(investigator_app) as client:
        assert "No AI explanation available" not in client.get("/").text


def test_the_banner_names_only_what_is_missing(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "k")
    with TestClient(investigator_app) as client:
        html = client.get("/").text
    assert "LLM_BASE_URL not set" in html and "LLM_API_KEY" not in html


def test_the_world_has_no_model_banner():
    with TestClient(world_app) as client:
        assert "No AI explanation" not in client.get("/").text


def test_templates_escape_markup_from_untrusted_text():
    template = make_templates().env.from_string("{{ untrusted }}")
    assert template.render(untrusted="<script>alert(1)</script>") == "&lt;script&gt;alert(1)&lt;/script&gt;"


def test_starting_an_app_writes_a_log_file_and_hides_the_key(monkeypatch, tmp_data_dir):
    monkeypatch.setenv("LLM_API_KEY", "sk-secret-for-the-test")
    import logging

    with TestClient(investigator_app):
        logging.getLogger("rca").info("calling the model with sk-secret-for-the-test")
    written = (tmp_data_dir / "logs" / "investigator.jsonl").read_text()
    assert "calling the model" in written and "sk-secret-for-the-test" not in written
