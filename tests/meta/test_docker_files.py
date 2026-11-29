"""Static checks of the Docker files (Docker cannot run in the cloud sandbox): they parse and keep the deployment rules."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_compose_parses_and_keeps_the_rules():
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    services = compose["services"]
    assert set(services) == {"init", "shop", "investigator", "ui"}
    for name in ("shop", "investigator", "ui"):
        service = services[name]
        assert all(port.startswith("127.0.0.1:") for port in service["ports"])
        assert "health" in " ".join(service["healthcheck"]["test"])
        assert service["read_only"] is True and service["cap_drop"] == ["ALL"]
    assert services["shop"]["command"][3] == "rca.shop.app:app"
    assert services["investigator"]["command"][3] == "rca.console.app:app"
    assert services["ui"]["volumes"][0].startswith("rca-data:/app/data")  # its code opens the database read-only
    text = (ROOT / "docker-compose.yml").read_text()
    assert "API_KEY=" not in text and "SECRET_KEY=" not in text  # secrets only from .env


def test_dockerfile_runs_as_a_non_root_user_and_bakes_in_no_secret():
    lines = [line.strip() for line in (ROOT / "Dockerfile").read_text().splitlines() if line.strip()]
    instructions = [line.split()[0] for line in lines if not line.startswith("#")]
    assert instructions.count("FROM") == 2 and "USER" in instructions
    assert next(line for line in reversed(lines) if line.startswith("USER")) == "USER rca"
    assert not any(line.startswith(("ENV", "ARG")) and ("KEY" in line or "SECRET" in line) for line in lines)
    assert (ROOT / "docker" / "init.sh").read_text().startswith("#!/bin/sh")
