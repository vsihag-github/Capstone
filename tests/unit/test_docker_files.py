# ruff: noqa: E501
"""Static checks of the delivery files (T20). Docker itself is not needed; `tools/clean_machine_test.sh` builds where it is available."""

import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def compose():
    return yaml.safe_load((ROOT / "docker-compose.yml").read_text())


def test_three_programs_each_with_a_healthcheck_and_loopback_ports(compose):
    services = compose["services"]
    assert {"shop", "investigator", "ui"} <= set(services)
    for name in ("shop", "investigator", "ui"):
        service = services[name]
        assert service["healthcheck"]["test"][0] == "CMD" and "curl" in service["healthcheck"]["test"][1]
        assert all(p.startswith("127.0.0.1:") for p in service["ports"]), name  # never published to the network
    assert services["investigator"]["depends_on"]["shop"]["condition"] == "service_healthy"
    assert services["ui"]["depends_on"]["investigator"]["condition"] == "service_healthy"


def test_compose_holds_no_secret_values(compose):
    text = (ROOT / "docker-compose.yml").read_text()
    assert not re.search(r"(?i)(api_key|token|secret|password)\s*[:=]\s*\S+", text)
    env = compose["x-rca"]["environment"]
    assert not [
        k for k in env if "KEY" in k or "TOKEN" in k or "SECRET" in k
    ]  # keys come from .env at run time, never from the file
    assert compose["x-rca"]["env_file"][0]["path"] == ".env"


def test_containers_are_locked_down(compose):
    base = compose["x-rca"]
    assert base["read_only"] is True and base["cap_drop"] == ["ALL"] and "no-new-privileges:true" in base["security_opt"]


def test_dockerfile_runs_as_a_non_root_user_from_the_lock_file():
    text = (ROOT / "Dockerfile").read_text()
    assert re.search(r"^USER rca$", text, re.M) and "useradd" in text
    assert text.count("uv sync --locked") == 2 and "--no-dev" in text
    assert "python:3.12" in text and (ROOT / ".python-version").read_text().strip().startswith("3.12")
    assert not re.search(r"(?i)^(ENV|ARG)\s+\w*(KEY|TOKEN|SECRET|PASSWORD)\w*", text, re.M)
    assert "COPY .env" not in text and not re.search(r"COPY\s+\.\s", text)  # only named folders are copied


def test_dockerignore_keeps_secrets_and_data_out_of_the_image():
    lines = (ROOT / ".dockerignore").read_text().split()
    for must in (".env", ".git", "data", "models"):
        assert must in lines


def test_ci_workflow_runs_ruff_and_the_unit_tests_with_uv_and_the_lock_file():
    workflow = (ROOT / ".github/workflows/ci.yml").read_text()
    data = yaml.safe_load(workflow)
    assert "uv sync --locked" in workflow and "ruff check" in workflow and 'pytest tests/unit -m "not owed"' in workflow
    assert data["permissions"] == {"contents": "read"} and "secrets." not in workflow


def test_init_script_and_clean_machine_script_exist_and_are_executable():
    for path in ("docker/init.sh", "tools/clean_machine_test.sh"):
        file = ROOT / path
        assert file.is_file() and file.stat().st_mode & 0o111, path
    assert "set -euo pipefail" in (ROOT / "tools/clean_machine_test.sh").read_text()
