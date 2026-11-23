"""tools/check_env.py: the variable table equals the code, and the checker prints names and verdicts, never values."""

import importlib.util
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("check_env", ROOT / "tools" / "check_env.py")
check_env = importlib.util.module_from_spec(spec)
sys.modules["check_env"] = check_env
spec.loader.exec_module(check_env)

SECRET = "sk-test-0123456789abcdef-NOT-A-REAL-KEY"


def run(tmp_path, text, capsys, *args):
    path = tmp_path / ".env"
    path.write_text(text, encoding="utf-8")
    code = check_env.main(["--env", str(path), *args])
    return code, capsys.readouterr().out


def test_registry_equals_the_variables_found_in_the_code():
    found, documented = check_env.scan_code(), {v.name for v in check_env.VARIABLES}
    assert found == documented, f"in code only: {sorted(found - documented)}; documented only: {sorted(documented - found)}"


def test_documentation_table_equals_the_registry():
    text = (ROOT / "docs" / "CONFIGURATION.md").read_text(encoding="utf-8")
    section = text.split("## 2. The variables", 1)[1].split("Not read by this project", 1)[0]  # the generated tables only
    rows = re.findall(r"^\| `([A-Z][A-Z0-9_]+)` \|", section, flags=re.MULTILINE)
    assert sorted(rows) == sorted(v.name for v in check_env.VARIABLES)
    assert check_env.render_all_tables() in text, "docs/CONFIGURATION.md is stale: run tools/check_env.py --table"


def test_every_settings_field_is_documented():
    config = (ROOT / "src" / "rca" / "core" / "config.py").read_text(encoding="utf-8")
    read = set(re.findall(r'"((?:RCA|LLM|EMBEDDINGS)_[A-Z_]+)"', config)) - check_env.SCAN_IGNORE
    assert read <= set(check_env.BY_NAME)


def test_registry_rows_are_well_formed():
    for var in check_env.VARIABLES:
        assert var.group in check_env.GROUPS and var.purpose and var.default and var.example
        assert var.secret == (var.kind == "secret")
        assert "sk-lf-" not in var.example and "pk-lf-" not in var.example
        if var.kind == "enum":
            assert var.choices


def test_good_file_passes_and_no_value_is_printed(tmp_path, capsys):
    cert = tmp_path / "ca.crt"
    cert.write_text("-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n")
    text = f"LLM_BASE_URL=https://example.test:1034/v1\nLLM_API_KEY={SECRET}\nLLM_CA_CERT={cert}\nRCA_DISPLAY_TZ=Asia/Kolkata\n"
    code, out = run(tmp_path, text, capsys, "--require", "chat")
    assert code == 0 and "RESULT: 0 error(s)" in out
    for value in (SECRET, "example.test", str(cert), "Asia/Kolkata"):
        assert value not in out


def test_wrong_values_are_reported_without_echoing_them(tmp_path, capsys):
    secret_url = "https://user:topsecretpass@bad host/v1"
    text = (
        f"LLM_BASE_URL={secret_url}\nRCA_WORLD_PORT=99999\nRCA_EMBEDDER=sometimes\n"
        "RCA_DISPLAY_TZ=Mars/Base\nLLM_CA_CERT=/no/such/ca.crt\n"
    )
    code, out = run(tmp_path, text, capsys)
    assert code == 1
    for name in ("LLM_BASE_URL", "RCA_WORLD_PORT", "RCA_EMBEDDER", "RCA_DISPLAY_TZ", "LLM_CA_CERT"):
        assert f"[FAIL] {name}:" in out
    for value in ("topsecretpass", "bad host", "99999", "sometimes", "Mars/Base", "/no/such"):
        assert value not in out


def test_unknown_names_get_a_hint(tmp_path, capsys):
    code, out = run(tmp_path, "LLM_API_KYE=abc\nRCA_DEMO_MODEE=1\nPATH_EXTRA=1\n", capsys)
    assert code == 1
    assert "[FAIL] LLM_API_KYE: unknown name" in out and "did you mean LLM_API_KEY" in out
    assert "RCA_DEMO_MODE" in out and "[note] PATH_EXTRA" in out


def test_missing_required_groups(tmp_path, capsys):
    code, out = run(tmp_path, "LLM_BASE_URL=https://h:1/v1\n", capsys, "--require", "chat,tracing")
    assert code == 1
    assert "group:chat: required but missing: LLM_API_KEY" in out
    assert "group:tracing: required but missing: LANGFUSE_BASE_URL, LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY" in out
    code, out = run(tmp_path, "LLM_BASE_URL=https://h:1/v1\n", capsys)  # not required: a warning, not an error
    assert code == 0 and "[warn] group:chat: partly set" in out


def test_remote_embedder_requires_the_embeddings_settings(tmp_path, capsys):
    code, out = run(tmp_path, "RCA_EMBEDDER=remote\n", capsys)
    assert code == 1 and "group:embeddings: required but missing" in out


def test_langfuse_host_alias_counts_and_trace_content_needs_exactly_one(tmp_path, capsys):
    text = "LANGFUSE_HOST=https://us.cloud.langfuse.com\nLANGFUSE_PUBLIC_KEY=a\nLANGFUSE_SECRET_KEY=b\nRCA_TRACE_CONTENT=true\n"
    code, out = run(tmp_path, text, capsys, "--require", "tracing")
    assert code == 0 and "group:tracing: complete" in out
    assert "[warn] RCA_TRACE_CONTENT: only the exact value 1" in out


def test_syntax_problems_and_duplicates(tmp_path, capsys):
    code, out = run(tmp_path, 'just words\nLLM_MODEL=a\nLLM_MODEL=b\nRCA_DATA_DIR="unclosed\n', capsys)
    assert code == 1
    assert "[FAIL] line 1: no `=`" in out and "[warn] LLM_MODEL: appears more than once" in out and "line 4" in out


def test_quotes_comments_and_export_prefix(tmp_path):
    path = tmp_path / "e"
    path.write_text('export LLM_MODEL="Qwen/Qwen3-8B"  # trailing\nRCA_UI_PORT=8501 # port\n', encoding="utf-8")
    values, problems, _ = check_env.parse_env_file(path)
    assert values == {"LLM_MODEL": "Qwen/Qwen3-8B", "RCA_UI_PORT": "8501"} and not problems


def test_same_certificate_for_both_services_is_flagged(tmp_path, capsys):
    cert = tmp_path / "ca.crt"
    cert.write_text("-----BEGIN CERTIFICATE-----\nAAAA\n")
    code, out = run(tmp_path, f"LLM_CA_CERT={cert}\nEMBEDDINGS_CA_CERT={cert}\n", capsys)
    assert "[warn] EMBEDDINGS_CA_CERT: same file as LLM_CA_CERT" in out


def test_secret_with_stray_quote_or_space_is_an_error(tmp_path, capsys):
    code, out = run(tmp_path, f'LLM_API_KEY="{SECRET} \n', capsys)
    assert code == 1 and SECRET not in out


def test_environment_mode_reads_only_project_prefixes(monkeypatch, capsys):
    for name in list(check_env.BY_NAME):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LLM_API_KEY", SECRET)
    monkeypatch.setenv("UNRELATED_THING", "x")
    monkeypatch.setenv("RCA_TYPO_VAR", "x")
    code = check_env.main(["--environ"])
    out = capsys.readouterr().out
    assert code == 1 and "RCA_TYPO_VAR" in out and "UNRELATED_THING" not in out and SECRET not in out


def test_missing_file_exits_2(tmp_path, capsys):
    assert check_env.main(["--env", str(tmp_path / "nope")]) == 2


def test_env_example_has_no_unknown_names(capsys):
    check_env.main(["--env", str(ROOT / ".env.example")])
    out = capsys.readouterr().out
    assert "unknown name" not in out, out


@pytest.mark.parametrize("value", ["https://h:1/v1", "http://localhost:9/v1"])
def test_good_urls(value):
    report = check_env.Report()
    check_env._check_url(value, "X", report)
    assert report.errors == 0
