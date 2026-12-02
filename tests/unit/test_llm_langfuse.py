"""Opt-in Langfuse telemetry is metadata-only and cannot block model attempts."""

import asyncio
import json
from datetime import UTC, datetime
from urllib.parse import urlsplit

import httpx
import pytest
from tests.doubles.fake_llm import FakeLLM

from rca.core.config import Settings
from rca.llm.client import ModelClient
from rca.llm.gateway import CallBudget, CallLog, Gateway, ModelUnavailable
from rca.llm.langfuse import Langfuse


def gateway(fake, tmp_path, langfuse):
    settings = Settings(llm_api_key="private-model-key", llm_base_url="https://model.invalid/v1")
    return Gateway(settings, client=ModelClient(settings, transport=fake.transport()),
                   log=CallLog(tmp_path / "investigator.db"), langfuse=langfuse, sleep=lambda _: asyncio.sleep(0))


def span_of(request):
    """The one span in an OTLP export, and its attributes as a plain dict."""
    span = json.loads(request.content)["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
    return span, {item["key"]: item["value"]["stringValue"] for item in span["attributes"]}


@pytest.mark.asyncio
async def test_attempts_and_retries_export_metadata_not_model_content(tmp_path):
    captured = []

    def ingest(request):
        captured.append(request)
        return httpx.Response(200, json={})

    sink = Langfuse("https://langfuse.invalid", "public", "secret", transport=httpx.MockTransport(ingest))
    model = gateway(FakeLLM(500, "sensitive-model-output"), tmp_path, sink)
    assert await model.chat_text("private-system-prompt", "private-user-prompt", "extract", "INV-42", CallBudget()) == \
           "sensitive-model-output"
    assert len(captured) == 2  # one span per attempt: the failed one and the retry
    assert all(request.url == "https://langfuse.invalid/api/public/otel/v1/traces" for request in captured)
    assert all(request.headers["authorization"].startswith("Basic ") for request in captured)
    assert all(request.headers["x-langfuse-ingestion-version"] == "4" for request in captured)

    (first, first_attrs), (second, second_attrs) = (span_of(request) for request in captured)
    assert first["traceId"] == second["traceId"] and len(first["traceId"]) == 32  # one trace per investigation
    assert first["spanId"] != second["spanId"] and len(first["spanId"]) == 16
    assert first["name"] == second["name"] == "extract"  # the purpose names the generation
    for attrs in (first_attrs, second_attrs):
        assert attrs["langfuse.observation.type"] == "generation"
        assert attrs["langfuse.trace.name"] == "rca-investigation"
        assert attrs["langfuse.trace.metadata.investigation_id"] == "INV-42"
        assert attrs["langfuse.observation.model.name"] == model.settings.llm_model
    assert [first_attrs["langfuse.observation.metadata.outcome"], second_attrs["langfuse.observation.metadata.outcome"]] \
           == ["unreachable", "ok"]
    assert [first_attrs["langfuse.observation.metadata.attempt"], second_attrs["langfuse.observation.metadata.attempt"]] \
           == ["1", "2"]
    assert (first["status"]["code"], second["status"]["code"]) == (2, 1)  # a failed attempt shows as an error in Langfuse
    assert (first_attrs["langfuse.observation.level"], second_attrs["langfuse.observation.level"]) == ("ERROR", "DEFAULT")
    assert json.loads(second_attrs["langfuse.observation.usage_details"]) == {"input": 10, "output": 5}
    assert all(int(span["startTimeUnixNano"]) <= int(span["endTimeUnixNano"]) for span in (first, second))

    # Metadata only: no input or output attribute exists, and nothing private is on the wire.
    assert not any(key.startswith(("langfuse.observation.input", "langfuse.observation.output"))
                   for attrs in (first_attrs, second_attrs) for key in attrs)
    wire = " ".join(request.content.decode() for request in captured)
    assert not any(secret in wire for secret in
                   ("private-system-prompt", "private-user-prompt", "sensitive-model-output",
                    "private-model-key", "public", "secret"))


@pytest.mark.asyncio
async def test_unavailable_langfuse_does_not_change_model_success_or_failure(tmp_path):
    def down(request):
        raise httpx.ConnectError("remote unavailable")

    sink = Langfuse("https://langfuse.invalid", "public", "secret", transport=httpx.MockTransport(down))
    assert await gateway(FakeLLM("ok"), tmp_path, sink).chat_text(
        "s", "u", "extract", "INV-1", CallBudget()) == "ok"
    with pytest.raises(ModelUnavailable, match="model key rejected"):
        await gateway(FakeLLM(401), tmp_path, sink).chat_text("s", "u", "extract", "INV-2", CallBudget())


def test_disabled_unless_both_keys_and_host_is_safe(monkeypatch):
    monkeypatch.delenv("LANGFUSE_BASE_URL", raising=False)
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "public")
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    assert Langfuse.from_env() is None
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "secret")
    monkeypatch.setenv("LANGFUSE_HOST", "http://localhost:3000")
    assert Langfuse.from_env() is None
    for host in ("https://someone:password@langfuse.invalid", "https://langfuse.invalid/secret", "https://langfuse.invalid?key=1"):
        with pytest.raises(ValueError):
            Langfuse(host, "public", "secret")
    monkeypatch.setenv("LANGFUSE_HOST", "https://langfuse.invalid")
    assert urlsplit(Langfuse.from_env().host).hostname == "langfuse.invalid"


def _keyed(monkeypatch, *, base=None, host=None):
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "public")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "secret")
    for name, value in (("LANGFUSE_BASE_URL", base), ("LANGFUSE_HOST", host)):
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)


def test_the_region_comes_from_base_url_then_host_then_the_eu_default(monkeypatch):
    _keyed(monkeypatch, base="https://us.cloud.langfuse.com", host="https://old.invalid")
    assert Langfuse.from_env().host == "https://us.cloud.langfuse.com"  # Langfuse's own name wins
    _keyed(monkeypatch, host="https://old.invalid")
    assert Langfuse.from_env().host == "https://old.invalid"  # the older name still works
    _keyed(monkeypatch)
    assert Langfuse.from_env().host == "https://cloud.langfuse.com"  # no region given: the EU default


def test_an_unsafe_base_url_disables_export_instead_of_falling_back_to_another_host(monkeypatch):
    _keyed(monkeypatch, base="http://us.cloud.langfuse.com", host="https://old.invalid")
    assert Langfuse.from_env() is None


async def _record_once(sink):
    now = datetime.now(UTC)
    await sink.record(investigation_id="INV-1", purpose="extract", attempt=1, model="m", outcome="ok", start=now,
                      end=now, prompt_tokens=1, completion_tokens=1, queue_ms=0.0, wire_ms=1.0)


@pytest.mark.asyncio
async def test_a_rejected_key_is_reported_as_http_401_and_never_logs_a_credential(caplog):
    sink = Langfuse("https://langfuse.invalid", "public-key-123", "secret-key-456",
                    transport=httpx.MockTransport(lambda request: httpx.Response(401, json={"message": "Invalid credentials"})))
    with caplog.at_level("WARNING", logger="rca.llm.langfuse"):
        await _record_once(sink)
    assert "HTTP 401" in caplog.text
    assert "public-key-123" not in caplog.text and "secret-key-456" not in caplog.text


@pytest.mark.asyncio
async def test_spans_that_langfuse_accepts_with_200_but_drops_are_reported(caplog):
    dropped = httpx.Response(200, json={"partialSuccess": {"rejectedSpans": 1, "errorMessage": "bad span"}})
    sink = Langfuse("https://langfuse.invalid", "public", "secret", transport=httpx.MockTransport(lambda request: dropped))
    with caplog.at_level("WARNING", logger="rca.llm.langfuse"):
        await _record_once(sink)
    assert "rejected 1 span" in caplog.text


@pytest.mark.asyncio
async def test_a_clean_200_logs_nothing(caplog):
    sink = Langfuse("https://langfuse.invalid", "public", "secret",
                    transport=httpx.MockTransport(lambda request: httpx.Response(200, json={})))
    with caplog.at_level("WARNING", logger="rca.llm.langfuse"):
        await _record_once(sink)
    assert caplog.text == ""
