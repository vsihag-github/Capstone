#!/usr/bin/env python3
"""Check a `.env` file (or the environment) against the settings this project reads. Prints names and verdicts, never values.

    uv run python tools/check_env.py                 # ./.env if it exists, otherwise the process environment
    uv run python tools/check_env.py --env path/to/.env
    uv run python tools/check_env.py --environ       # the process environment only
    uv run python tools/check_env.py --require chat,embeddings,tracing
    uv run python tools/check_env.py --table         # print the Markdown tables used in docs/CONFIGURATION.md

It reports: missing required variables, unknown names (typos), malformed URLs, ports, switches and time zones, and certificate
files that do not exist. A verdict line holds a variable's NAME and a short reason; a value is never printed.
Exit code 0 when there is no error, 1 when there is at least one, 2 when the file cannot be read.

`VARIABLES` below is the one list of every variable the code and the tools read. `tests/unit/test_check_env.py` compares it with
a scan of `src/`, `tools/`, `docker/` and `.env.example`, so a variable added to the code without a row here fails the test.
"""

import argparse
import difflib
import os
import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT = Path(__file__).resolve().parents[1]
PREFIXES = ("RCA_", "LLM_", "EMBEDDINGS_", "LANGFUSE_", "INIT_")
TRUE_WORDS, FALSE_WORDS = {"1", "true", "yes"}, {"0", "false", "no"}


@dataclass(frozen=True)
class Var:
    name: str
    group: str  # chat | embeddings | tracing | programs | ui | tools
    kind: str  # text | secret | url | cert | port | enum | switch | tz | dir | host
    purpose: str
    default: str
    required: str  # "when" in plain words; "never" means always optional
    secret: bool
    example: str
    choices: tuple[str, ...] = ()


GROUPS = {
    "chat": "Chat model (the upGrad Qwen3-8B service)",
    "embeddings": "Embeddings (the upGrad bge-small service) and the encoder choice",
    "tracing": "Langfuse tracing",
    "programs": "The shop, the investigator and the data folder",
    "ui": "The Streamlit front end",
    "tools": "Docker, tests and the specification folder",
}

VARIABLES: tuple[Var, ...] = (
    Var(
        "LLM_BASE_URL",
        "chat",
        "url",
        "Base URL of the chat endpoint; it already ends in `/v1`, the code appends `/chat/completions`.",
        "(empty)",
        "you want AI explanations (with `LLM_API_KEY`)",
        False,
        "https://HOST:PORT/v1",
    ),
    Var(
        "LLM_API_KEY",
        "chat",
        "secret",
        "Key for the chat endpoint. Sent as a bearer token, never logged or traced.",
        "(empty)",
        "you want AI explanations (with `LLM_BASE_URL`)",
        True,
        "replace-with-your-key",
    ),
    Var("LLM_MODEL", "chat", "text", "Model id sent to the chat endpoint.", "`Qwen/Qwen3-8B`", "never", False, "Qwen/Qwen3-8B"),
    Var(
        "LLM_CA_CERT",
        "chat",
        "cert",
        "PEM file that verifies the chat endpoint's certificate (the upGrad VM has its own CA). TLS verification stays on.",
        "(empty: the system certificates)",
        "the endpoint uses a private CA",
        False,
        "./data/certs/vm04-ca.crt",
    ),
    Var(
        "EMBEDDINGS_BASE_URL",
        "embeddings",
        "url",
        "Base URL of the hosted embeddings endpoint (ends in `/v1`).",
        "(empty)",
        "`RCA_EMBEDDER=remote`, or `auto` and you want the hosted encoder (with the key)",
        False,
        "https://HOST:PORT/v1",
    ),
    Var(
        "EMBEDDINGS_API_KEY",
        "embeddings",
        "secret",
        "Key for the embeddings endpoint (a different key from the chat key).",
        "(empty)",
        "`RCA_EMBEDDER=remote`, or `auto` and you want the hosted encoder (with the URL)",
        True,
        "replace-with-your-key",
    ),
    Var(
        "EMBEDDINGS_MODEL",
        "embeddings",
        "text",
        "Model id sent to the embeddings endpoint.",
        "`bge-small-en-v1.5`",
        "never",
        False,
        "bge-small-en-v1.5",
    ),
    Var(
        "EMBEDDINGS_CA_CERT",
        "embeddings",
        "cert",
        "PEM file for the embeddings endpoint. It is a different file from the chat one (vm02, not vm04).",
        "(empty: the system certificates)",
        "the endpoint uses a private CA",
        False,
        "./data/certs/vm02-ca.crt",
    ),
    Var(
        "RCA_EMBEDDER",
        "embeddings",
        "enum",
        "Which encoder builds and queries the corpus index: `auto` = hosted when its URL and "
        "key are set, else the local ONNX model; `remote` = hosted only; `local` = offline only. Tests always use `local`.",
        "`auto`",
        "never",
        False,
        "local",
        ("auto", "local", "remote"),
    ),
    Var(
        "LANGFUSE_BASE_URL",
        "tracing",
        "url",
        "Langfuse server URL (the region your project lives in). Wins over `LANGFUSE_HOST`.",
        "(empty)",
        "you want traces (with both keys)",
        False,
        "https://cloud.langfuse.com",
    ),
    Var(
        "LANGFUSE_HOST",
        "tracing",
        "url",
        "The older name of `LANGFUSE_BASE_URL`; used only if `LANGFUSE_BASE_URL` is not set.",
        "(empty)",
        "never (use `LANGFUSE_BASE_URL`)",
        False,
        "https://us.cloud.langfuse.com",
    ),
    Var(
        "LANGFUSE_PUBLIC_KEY",
        "tracing",
        "secret",
        "Langfuse project public key (`pk-lf-...`). Treated as a secret here.",
        "(empty)",
        "you want traces",
        True,
        "replace-with-your-public-key",
    ),
    Var(
        "LANGFUSE_SECRET_KEY",
        "tracing",
        "secret",
        "Langfuse project secret key (`sk-lf-...`).",
        "(empty)",
        "you want traces",
        True,
        "replace-with-your-secret-key",
    ),
    Var(
        "RCA_TRACE_CONTENT",
        "tracing",
        "switch",
        "`1` attaches prompt and reply text to traces (scrubbed). Only the exact value `1` turns it on.",
        "(off: sizes, counts and hashes only)",
        "never",
        False,
        "1",
    ),
    Var(
        "RCA_DATA_DIR",
        "programs",
        "dir",
        "Folder for the databases (catalog, telemetry, corpus index, investigator store) and logs.",
        "`./data`",
        "never (`/app/data` in Docker)",
        False,
        "./data",
    ),
    Var("RCA_WORLD_PORT", "programs", "port", "Port of the shop (the world program).", "`8100`", "never", False, "8100"),
    Var("RCA_INVESTIGATOR_PORT", "programs", "port", "Port of the investigator program.", "`8200`", "never", False, "8200"),
    Var(
        "RCA_DEMO_MODE",
        "programs",
        "switch",
        "`1`, `true` or `yes`: the presenter's operator routes (inject, reset, the markers route) answer. It does "
        "**not** stop investigations. Any other value is off.",
        "off (on in `docker-compose.yml`)",
        "never",
        False,
        "1",
    ),
    Var(
        "RCA_COLLECT_INVESTIGATIONS",
        "programs",
        "switch",
        "`0`, `false` or `no` stops the investigator from running queued investigations (they stay `queued`). "
        "Anything else runs them: Rule-based baseline checks, re-test, then a checked rule-based report with no model call.",
        "on",
        "never",
        False,
        "0",
    ),
    Var(
        "RCA_AGENT_CONFIG",
        "programs",
        "path",
        "The agent's JSON config file (prompts, node budgets, planner rule, strategies; `tools/agent_config.py`). Unset: the "
        "defaults in `rca.agent.prompts`. A held-out agent run requires it (the frozen `dev-final-v1` file).",
        "unset (defaults)",
        "never",
        False,
        "data/agent/agent.json",
    ),
    Var(
        "RCA_LLM_CACHE_MODE",
        "programs",
        "choice",
        "The agent's response cache in the evaluation harness: `readwrite` (default), `replay` (no endpoint call; a miss "
        "fails) or `off`.",
        "readwrite",
        "never",
        False,
        "replay",
    ),
    Var(
        "RCA_SIMULATOR",
        "programs",
        "switch",
        "`0`, `false` or `no` starts the shop with no simulated shoppers.",
        "on",
        "never",
        False,
        "0",
    ),
    Var(
        "RCA_DISPLAY_TZ",
        "programs",
        "tz",
        "IANA time zone used to display times. Stored times stay UTC.",
        "`UTC`",
        "never",
        False,
        "Asia/Kolkata",
    ),
    Var("RCA_UI_PORT", "ui", "port", "Port of the Streamlit front end.", "`8501`", "never", False, "8501"),
    Var(
        "RCA_UI_ADDRESS",
        "ui",
        "host",
        "Address the front end listens on. Keep `127.0.0.1` unless it runs in a container.",
        "`127.0.0.1`",
        "never (`0.0.0.0` in Docker)",
        False,
        "127.0.0.1",
    ),
    Var(
        "RCA_INVESTIGATOR_URL",
        "ui",
        "url",
        "Where the front end finds the investigator.",
        "`http://127.0.0.1:<RCA_INVESTIGATOR_PORT>`",
        "the program runs on another host (Docker: `http://investigator:8200`)",
        False,
        "http://127.0.0.1:8200",
    ),
    Var(
        "RCA_WORLD_URL",
        "ui",
        "url",
        "Where the front end finds the shop (demo controls).",
        "`http://127.0.0.1:<RCA_WORLD_PORT>`",
        "the program runs on another host (Docker: `http://shop:8100`)",
        False,
        "http://127.0.0.1:8100",
    ),
    Var(
        "RCA_SPEC_DIR",
        "tools",
        "dir",
        "Folder holding the specification (`spec/`), for tests and experiments.",
        "`./spec` of the repository",
        "never",
        False,
        "./spec",
    ),
    Var(
        "INIT_BUILD_CORPUS",
        "tools",
        "switch",
        "Docker init step only: `1` also builds the retrieval index (`docker/init.sh`).",
        "`0`",
        "never",
        False,
        "1",
    ),
    Var(
        "RCA_CHROMIUM",
        "tools",
        "text",
        "Path of a Chromium binary for the browser tests, when Playwright's own build is missing.",
        "(empty: Playwright's browser or the cached one)",
        "never",
        False,
        "/usr/bin/chromium",
    ),
)
BY_NAME = {v.name: v for v in VARIABLES}
SCAN_IGNORE = frozenset({"LLM_ENV_VARS"})  # a Python constant that holds names, not a variable


# ---------------------------------------------------------------------------------------------------------------- the table
def render_table(group: str) -> str:
    rows = ["| Name | Purpose | Default | Required when | Secret | Example |", "|---|---|---|---|---|---|"]
    for v in VARIABLES:
        if v.group == group:
            required = v.required if v.required != "never" else "never (optional)"
            rows.append(
                f"| `{v.name}` | {v.purpose} | {v.default} | {required} | {'yes' if v.secret else 'no'} | `{v.example}` |"
            )
    return "\n".join(rows)


def render_all_tables() -> str:
    return "\n\n".join(f"### {title}\n\n{render_table(key)}" for key, title in GROUPS.items())


def scan_code(root: Path = ROOT) -> set[str]:
    """Every variable name that appears in the code, the tools, the Docker files and `.env.example` (not this file)."""
    pattern = re.compile(r"\b(?:RCA|LLM|EMBEDDINGS|LANGFUSE|INIT)_[A-Z0-9_]*[A-Z0-9]\b")
    files = [
        *(root / "src").rglob("*.py"),
        *(root / "docker").glob("*"),
        *(root / "tools").glob("*"),
        root / "docker-compose.yml",
    ]
    files += [root / ".env.example", root / "tests" / "conftest.py", root / "Dockerfile"]
    found: set[str] = set()
    for path in files:
        if not path.is_file() or path.resolve() == Path(__file__).resolve() or path.suffix in {".pyc", ".json"}:
            continue
        found |= set(pattern.findall(path.read_text(encoding="utf-8", errors="ignore")))
    return found - SCAN_IGNORE


# ---------------------------------------------------------------------------------------------------------------- reading
def parse_env_file(path: Path) -> tuple[dict[str, str], list[tuple[int, str]], list[str]]:
    """(values, problems as (line number, reason), duplicate names). Never returns a value to a printer."""
    values: dict[str, str] = {}
    problems: list[tuple[int, str]] = []
    duplicates: list[str] = []
    for number, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        if "=" not in line:
            problems.append((number, "no `=` on this line"))
            continue
        name, value = line.split("=", 1)
        name, value = name.strip(), value.strip()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
            problems.append((number, "the name has characters other than letters, digits and underscore"))
            continue
        if value[:1] in {'"', "'"}:
            end = value.find(value[0], 1)
            if end == -1:
                problems.append((number, f"{name}: an opening quote with no closing quote"))
                continue
            value = value[1:end]
        else:
            value = re.split(r"\s#", value, maxsplit=1)[0].strip()
        if name in values:
            duplicates.append(name)
        values[name] = value
    return values, problems, duplicates


# ---------------------------------------------------------------------------------------------------------------- checking
class Report:
    def __init__(self) -> None:
        self.lines: list[str] = []
        self.errors = self.warnings = 0

    def add(self, level: str, name: str, message: str) -> None:
        tag = {"ok": "[ok  ]", "warn": "[warn]", "error": "[FAIL]", "note": "[note]"}[level]
        self.lines.append(f"{tag} {name}: {message}")
        self.errors += level == "error"
        self.warnings += level == "warn"


def _check_url(value: str, name: str, report: Report, expect_v1: bool = False) -> None:
    parts = urlsplit(value)
    try:
        port = parts.port
    except ValueError:
        report.add("error", name, "the port in the URL is not a number between 0 and 65535")
        return
    if re.search(r"\s", value) or parts.scheme not in {"http", "https"} or not parts.hostname:
        report.add("error", name, "not a valid URL: it must look like https://host:port/path (no spaces)")
    elif parts.scheme == "http" and parts.hostname not in {"127.0.0.1", "localhost", "::1"} and "." in parts.hostname:
        report.add("warn", name, "plain http to a remote host: traffic and keys would not be encrypted")
    elif expect_v1 and not parts.path.rstrip("/").endswith("/v1"):
        report.add("warn", name, "does not end in /v1; the upGrad endpoints do, and the code appends only the final path")
    else:
        report.add("ok", name, f"URL looks valid (port {port or 'default'})")


def _check_cert(value: str, name: str, report: Report) -> None:
    path = Path(value).expanduser()
    if not path.is_file():
        where = "a relative path is read from the folder you run in" if not path.is_absolute() else "absolute path"
        report.add("error", name, f"certificate file not found ({where})")
        return
    try:
        head = path.read_bytes()[:200]
    except OSError:
        report.add("error", name, "certificate file exists but cannot be read")
        return
    if b"-----BEGIN CERTIFICATE-----" not in head:
        report.add("warn", name, "file exists but does not start like a PEM certificate (-----BEGIN CERTIFICATE-----)")
    else:
        report.add("ok", name, "certificate file found")


def _check_port(value: str, name: str, report: Report) -> None:
    if not value.isdigit() or not 0 <= int(value) <= 65535:
        report.add("error", name, "must be a whole number between 0 and 65535")
    else:
        report.add("ok", name, "valid port")


def _check_switch(value: str, name: str, report: Report) -> None:
    word = value.lower()
    if name == "RCA_TRACE_CONTENT" or name == "INIT_BUILD_CORPUS":
        if word == "1":
            report.add("ok", name, "on")
        elif word in {"", "0"}:
            report.add("ok", name, "off")
        else:
            report.add("warn", name, "only the exact value 1 turns this on; this value means off")
    elif word in TRUE_WORDS | FALSE_WORDS | {""}:
        report.add("ok", name, "on" if word in TRUE_WORDS else "off")
    else:
        report.add("warn", name, "not one of 1/true/yes or 0/false/no; the code reads it as the default")


def _check_value(var: Var, value: str, report: Report) -> None:
    if var.kind == "secret":
        has_space = bool(re.search(r"\s", value)) or value[:1] in {'"', "'"} or value[-1:] in {'"', "'"}
        if has_space:
            report.add("error", var.name, "is set but contains whitespace or a stray quote (check how it was copied)")
        else:
            report.add("ok", var.name, "set (value not shown)")
    elif var.kind == "url":
        _check_url(value, var.name, report, expect_v1=var.name in {"LLM_BASE_URL", "EMBEDDINGS_BASE_URL"})
    elif var.kind == "cert":
        _check_cert(value, var.name, report)
    elif var.kind == "port":
        _check_port(value, var.name, report)
    elif var.kind == "switch":
        _check_switch(value, var.name, report)
    elif var.kind == "enum":
        if value.lower() in var.choices:
            report.add("ok", var.name, f"valid ({'/'.join(var.choices)})")
        else:
            report.add("error", var.name, f"must be one of: {', '.join(var.choices)}")
    elif var.kind == "tz":
        try:
            ZoneInfo(value)
            report.add("ok", var.name, "known time zone")
        except (ZoneInfoNotFoundError, ValueError):
            report.add("error", var.name, "not a known IANA time zone (for example Asia/Kolkata or UTC)")
    elif var.kind == "dir":
        path = Path(value).expanduser()
        if path.exists() and not path.is_dir():
            report.add("error", var.name, "exists but is not a folder")
        elif path.is_dir():
            report.add("ok", var.name, "folder exists")
        elif var.name == "RCA_SPEC_DIR":
            report.add("error", var.name, "folder not found")
        else:
            report.add("note", var.name, "folder does not exist yet; the programs create it")
    elif var.kind == "host":
        if re.search(r"\s", value) or not value:
            report.add("error", var.name, "not a valid address")
        elif value in {"0.0.0.0", "::"}:
            report.add("warn", var.name, "listens on every network interface; fine in a container, not on a shared machine")
        else:
            report.add("ok", var.name, "address set")
    else:
        report.add("ok", var.name, "set")


def check(values: Mapping[str, str], required: set[str], file_mode: bool) -> Report:
    report = Report()
    given = {k: v.strip() for k, v in values.items() if v.strip()}
    blank = sorted(k for k, v in values.items() if not v.strip() and k in BY_NAME)
    for name in sorted(values):
        if name in BY_NAME:
            continue
        if name.startswith(PREFIXES):
            near = difflib.get_close_matches(name, list(BY_NAME), n=1, cutoff=0.7)
            hint = f"; did you mean {near[0]}?" if near else ""
            report.add("error", name, f"unknown name, no part of this project reads it{hint}")
        elif file_mode:
            near = difflib.get_close_matches(name, list(BY_NAME), n=1, cutoff=0.85)
            if near:
                report.add("warn", name, f"not used by this project; did you mean {near[0]}?")
            else:
                report.add("note", name, "not used by this project (ignored)")
    for var in VARIABLES:
        if var.name in given:
            _check_value(var, given[var.name], report)
    for name in blank:
        report.add("note", name, "present but empty (treated as not set)")

    embedder = given.get("RCA_EMBEDDER", "auto").lower()
    if embedder == "remote":
        required = required | {"embeddings"}
    host_set = bool({"LANGFUSE_BASE_URL", "LANGFUSE_HOST"} & set(given))
    groups = {
        "chat": ["LLM_BASE_URL", "LLM_API_KEY"],
        "embeddings": ["EMBEDDINGS_BASE_URL", "EMBEDDINGS_API_KEY"],
        "tracing": ["LANGFUSE_BASE_URL" if not host_set else "", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"],
    }
    consequence = {
        "chat": "the app runs without AI explanations",
        "embeddings": "the local encoder is used (RCA_EMBEDDER=auto)",
        "tracing": "tracing stays off",
    }
    for group, names in groups.items():
        names = [n for n in names if n]
        gap = [n for n in names if n not in given]
        total = 3 if group == "tracing" else 2
        if not gap:
            report.add("ok", f"group:{group}", "complete")
        elif group in required:
            report.add("error", f"group:{group}", f"required but missing: {', '.join(gap)}")
        elif len(gap) < total:
            report.add("warn", f"group:{group}", f"partly set, missing: {', '.join(gap)}; {consequence[group]}")
        else:
            report.add("note", f"group:{group}", "not set (optional unless you pass --require)")
    if "LANGFUSE_BASE_URL" in given and "LANGFUSE_HOST" in given:
        report.add("note", "LANGFUSE_HOST", "both host variables are set; LANGFUSE_BASE_URL wins")
    if given.get("LLM_CA_CERT") and given.get("LLM_CA_CERT") == given.get("EMBEDDINGS_CA_CERT"):
        report.add("warn", "EMBEDDINGS_CA_CERT", "same file as LLM_CA_CERT; the two upGrad services use different certificates")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    where = parser.add_mutually_exclusive_group()
    where.add_argument("--env", help="a .env file to check (default: ./.env if it exists)")
    where.add_argument("--environ", action="store_true", help="check the process environment instead of a file")
    parser.add_argument("--require", default="", help="comma list of groups that must be complete: chat, embeddings, tracing")
    parser.add_argument("--table", action="store_true", help="print the Markdown tables for docs/CONFIGURATION.md and exit")
    args = parser.parse_args(argv)
    if args.table:
        print(render_all_tables())
        return 0
    required = {g.strip() for g in args.require.split(",") if g.strip()}
    if unknown := required - {"chat", "embeddings", "tracing"}:
        parser.error(f"--require: unknown group {sorted(unknown)}")
    path = Path(args.env) if args.env else (ROOT / ".env" if not args.environ and (ROOT / ".env").is_file() else None)
    out: list[str] = []
    if path is not None:
        if not path.is_file():
            print(f"cannot read {path}: file not found")
            return 2
        try:
            values, problems, duplicates = parse_env_file(path)
        except (OSError, UnicodeDecodeError):
            print(f"cannot read {path}")
            return 2
        out.append(f"Checking {path} (names and verdicts only; values are never printed)")
        report = check(values, required, file_mode=True)
        for number, reason in problems:
            report.add("error", f"line {number}", reason)
        for name in sorted(set(duplicates)):
            report.add("warn", name, "appears more than once; the last one wins in this check, `uv run --env-file` may differ")
    else:
        out.append("Checking the process environment (names and verdicts only; values are never printed)")
        report = check({k: v for k, v in os.environ.items() if k.startswith(PREFIXES)}, required, file_mode=False)
    out += report.lines
    out.append(f"RESULT: {report.errors} error(s), {report.warnings} warning(s)")
    print("\n".join(out))
    return 1 if report.errors else 0


if __name__ == "__main__":
    sys.exit(main())
