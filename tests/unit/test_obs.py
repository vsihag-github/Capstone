"""T16 Langfuse tracing: trace structure on a fake client and the real SDK (offline), no-op when unset, no secrets."""

import asyncio
import json
import sqlite3
from datetime import timedelta

import pytest
from tests.doubles.fake_llm import FakeLLM

from rca.agent.store import InvestigationStore
from rca.core.config import Settings
from rca.llm.cache import ResponseCache
from rca.llm.client import ModelClient
from rca.llm.gateway import CallBudget, CallLog, Gateway
from rca.llm.prompt import Part
from rca.obs import NoopTracer, Tracer, build, get_tracer, set_tracer
from rca.obs.sanitize import args_summary, scrub
from rca.obs.tracing import configured, host_from, missing_variables
from rca.tools import call_tool
from tools_fixture import FAULT_START, context
from tools_fixture import build as build_data

SECRETS = {
    "LANGFUSE_SECRET_KEY": "sk-lf-very-secret-1234",
    "LANGFUSE_PUBLIC_KEY": "pk-lf-public-5678",
    "LLM_API_KEY": "llm-key-do-not-print",
}
ENV = {"LANGFUSE_HOST": "https://langfuse.example.invalid", **SECRETS}


class FakeObservation:
    """The part of the Langfuse client the tracer uses: observations that record what they were given and their children."""

    def __init__(self, kind="root", **fields):
        self.kind, self.fields, self.children, self.updates, self.ended = kind, fields, [], [], False

    def start_observation(self, **fields):
        child = FakeObservation(**fields)
        self.children.append(child)
        return child

    def create_event(self, **fields):
        self.children.append(FakeObservation(as_type="event", **fields))

    def update(self, **fields):
        self.updates.append(fields)

    def end(self):
        self.ended = True

    def merged(self):
        out = dict(self.fields)
        for update in self.updates:
            out.update({k: v for k, v in update.items() if v is not None})
            if "metadata" in update:
                out["metadata"] = {**self.fields.get("metadata", {}), **update["metadata"]}
        return out


class FakeClient(FakeObservation):
    def __init__(self):
        super().__init__("client")
        self.flushed = 0

    def start_observation(self, **fields):
        return super().start_observation(**fields)

    def flush(self):
        self.flushed += 1

    @property
    def roots(self):
        return self.children


@pytest.fixture
def traced(monkeypatch):
    for name, value in SECRETS.items():
        monkeypatch.setenv(name, value)
    client = FakeClient()
    tracer = Tracer(client)
    set_tracer(tracer)
    yield client, tracer
    set_tracer(None)


def make_gateway(fake, tmp_path, key=SECRETS["LLM_API_KEY"], cache=None):
    settings = Settings(llm_api_key=key, llm_base_url="https://example.invalid/v1")
    return Gateway(
        settings,
        client=ModelClient(settings, transport=fake.transport()),
        log=CallLog(tmp_path / "investigator.db"),
        cache=cache,
        sleep=lambda _: asyncio.sleep(0),
    )


def names(observation):
    return [child.fields["name"] for child in observation.children]


def window():
    return {"start": (FAULT_START - timedelta(minutes=30)).isoformat(), "end": (FAULT_START + timedelta(hours=1)).isoformat()}


# ---- configuration
def test_unset_or_partly_set_means_a_clean_no_op(monkeypatch):
    import langfuse

    monkeypatch.setattr(langfuse, "Langfuse", lambda **_: pytest.fail("a client was built although tracing is not configured"))
    assert isinstance(build({}), NoopTracer)
    for missing in ("LANGFUSE_HOST", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
        assert isinstance(build({k: v for k, v in ENV.items() if k != missing}), NoopTracer), missing
    assert isinstance(build({**ENV, "LANGFUSE_HOST": "  "}), NoopTracer)
    noop = build({})
    assert not noop.enabled
    with noop.investigation("inv"):
        noop.llm_start("inv", "extract", 1, model="m", max_tokens=1, prompt_tokens=1).end(outcome="ok")
        noop.tool_start("t", {}).end()
        noop.event("inv", "x", {})
    noop.end_investigation("inv")
    noop.flush()
    noop.close()


def test_all_three_variables_build_a_client_with_them_and_nothing_else_prints_them(monkeypatch, caplog):
    seen = {}
    import langfuse

    monkeypatch.setattr(langfuse, "Langfuse", lambda **kw: seen.update(kw) or FakeClient())
    tracer = build(ENV)
    assert tracer.enabled and seen == {
        "public_key": SECRETS["LANGFUSE_PUBLIC_KEY"], "secret_key": SECRETS["LANGFUSE_SECRET_KEY"], "host": ENV["LANGFUSE_HOST"],
    }  # fmt: skip
    assert not tracer.capture_content and build({**ENV, "RCA_TRACE_CONTENT": "1"}).capture_content
    assert all(value not in caplog.text for value in SECRETS.values())


def test_the_dashboards_langfuse_base_url_name_works_and_wins_over_the_older_host_name(monkeypatch):
    """The Langfuse dashboard now hands out LANGFUSE_BASE_URL (23 Nov 2026); the code first read only LANGFUSE_HOST."""
    import langfuse

    seen = {}
    monkeypatch.setattr(langfuse, "Langfuse", lambda **kw: seen.update(kw) or FakeClient())
    base = {k: v for k, v in ENV.items() if k != "LANGFUSE_HOST"}
    new_only = {**base, "LANGFUSE_BASE_URL": "https://us.cloud.langfuse.example.invalid"}
    assert configured(new_only) and build(new_only).enabled and seen["host"] == "https://us.cloud.langfuse.example.invalid"
    both = {**new_only, "LANGFUSE_HOST": "https://old.example.invalid"}
    assert host_from(both) == "https://us.cloud.langfuse.example.invalid"  # the new name wins
    assert host_from({**base, "LANGFUSE_BASE_URL": "  ", "LANGFUSE_HOST": "https://old.example.invalid"}) == "https://old.example.invalid"
    assert host_from(base) == ""


def test_missing_variables_name_what_the_dashboard_calls_the_host():
    assert missing_variables({}) == ["LANGFUSE_BASE_URL", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"]
    assert missing_variables(ENV) == []
    assert missing_variables({"LANGFUSE_BASE_URL": "https://x.invalid", **SECRETS}) == []
    assert missing_variables({"LANGFUSE_BASE_URL": "https://x.invalid"}) == ["LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"]


def test_a_broken_sdk_means_no_tracing_not_no_investigation(monkeypatch):
    import langfuse

    def boom(**_):
        raise RuntimeError("cannot connect")

    monkeypatch.setattr(langfuse, "Langfuse", boom)
    assert isinstance(build(ENV), NoopTracer)


def test_get_tracer_reads_the_environment_once(monkeypatch):
    for name in ENV:
        monkeypatch.delenv(name, raising=False)
    set_tracer(None)
    assert isinstance(get_tracer(), NoopTracer) and get_tracer() is get_tracer()
    set_tracer(None)


# ---- structure: one trace per investigation, spans for LLM calls, tool calls, events
async def test_one_trace_per_investigation_with_llm_tool_and_event_spans(traced, tmp_path):
    client, tracer = traced
    fake = FakeLLM("plan", "label")
    gateway = make_gateway(fake, tmp_path, cache=ResponseCache(tmp_path / "cache.db"))
    store = InvestigationStore(tmp_path / "inv.db")
    ctx = context(build_data(tmp_path / "data"))
    store.start("inv-1", "incident-1")
    store.claim("inv-1")
    with tracer.investigation("inv-1"):
        assert await gateway.chat_text("system", "question", "extract", "inv-1", CallBudget()) == "plan"
        evidence = call_tool("mix_vs_rate", {**window(), "dimension": "category"}, ctx)
        store.add_evidence("inv-1", evidence)
        assert await gateway.chat_text("system", "question", "extract", "inv-1", CallBudget()) == "plan"  # a cache hit
        assert await gateway.chat_text("system", "another", "extra_checks", "inv-2", CallBudget()) == "label"
    ctx.telemetry.close()
    store.finish_incomplete("inv-1", "no re-test")

    one, two = client.roots
    assert [r.fields["name"] for r in client.roots] == ["investigation", "investigation"]
    assert one.fields["metadata"]["investigation_id"] == "inv-1" and two.fields["metadata"]["investigation_id"] == "inv-2"
    assert names(one) == [
        "event:investigation_queued", "event:investigation_started", "llm:extract", "tool:mix_vs_rate",
        "event:tool_result", "llm:extract", "event:incomplete",
    ]  # fmt: skip
    assert one.ended and not two.ended  # the terminal event ended the first trace only
    live, tool, hit = one.children[2], one.children[3], one.children[5]
    merged = live.merged()
    assert live.fields["as_type"] == "generation" and merged["model"] == "Qwen/Qwen3-8B"
    assert merged["usage_details"] == {"input": 10, "output": 5, "total": 15}  # the server's counts
    assert merged["metadata"]["estimated_prompt_tokens"] > 0 and merged["metadata"]["cache_hit"] is False
    assert merged["model_parameters"] == {"max_tokens": 700, "temperature": 0} and merged["status_message"] == "ok"
    assert hit.merged()["metadata"]["cache_hit"] is True and hit.merged()["metadata"]["wire_ms"] == 0
    assert tool.fields["as_type"] == "tool" and tool.merged()["metadata"]["status"] == "ok"
    assert tool.merged()["metadata"]["n_numbers"] == len(evidence.numbers) > 0
    assert tool.fields["input"]["dimension"] == "category" and tool.ended and live.ended


async def test_a_failed_call_is_an_error_span_and_a_guard_rung_is_named(traced, tmp_path):
    client, tracer = traced
    fake = FakeLLM(503, 503)
    gateway = make_gateway(fake, tmp_path)
    parts = [Part("must", mandatory=True), Part("word " * 12000, priority=1)]
    with pytest.raises(Exception, match="unreachable"):
        await gateway.chat_text("s", parts, "extract", "inv-9", CallBudget())
    spans = [c for c in client.roots[0].children if c.fields["name"] == "llm:extract"]
    assert len(spans) == 2 and all(
        s.merged()["level"] == "ERROR" and s.merged()["status_message"] == "unreachable" for s in spans
    )
    assert spans[0].fields["metadata"]["guard_ladder"] == ["trim_parts"]


def test_a_tool_call_outside_an_investigation_makes_no_span_and_is_unchanged(traced, tmp_path):
    client, _ = traced
    ctx = context(build_data(tmp_path / "data"))
    evidence = call_tool("mix_vs_rate", {**window(), "dimension": "category"}, ctx)
    ctx.telemetry.close()
    assert evidence.status.value == "ok" and client.roots == []


def test_a_client_that_fails_never_disturbs_the_investigation(tmp_path):
    class Broken(FakeClient):
        def start_observation(self, **_):
            raise RuntimeError("network down")

        def flush(self):
            raise RuntimeError("network down")

    set_tracer(Tracer(Broken()))
    try:
        ctx = context(build_data(tmp_path / "data"))
        with get_tracer().investigation("inv"):
            evidence = call_tool("mix_vs_rate", {**window(), "dimension": "category"}, ctx)
        ctx.telemetry.close()
        store = InvestigationStore(tmp_path / "inv.db")
        store.start("inv", "i")
        get_tracer().flush()
        get_tracer().close()
        assert evidence.status.value == "ok" and store.get("inv")["state"] == "queued"
    finally:
        set_tracer(None)


# ---- no keys, no personal data
async def test_no_key_and_no_personal_data_in_any_attribute(traced, tmp_path):
    client, tracer = traced
    private = "Customer jane.doe@example.com phone +91 98765 43210 card 4111111111111111 token sk-live-abcdef1234567890 says hi"
    fake = FakeLLM("ok")
    gateway = make_gateway(fake, tmp_path)
    ctx = context(build_data(tmp_path / "data"))
    store = InvestigationStore(tmp_path / "inv.db")
    store.start("inv-1", "incident-1")
    with tracer.investigation("inv-1"):
        await gateway.chat_text("system", private, "extract", "inv-1", CallBudget())
        call_tool("search_evidence_text", {**window(), "query": "jane.doe@example.com payment"}, ctx)
        store.event("inv-1", "note", {"reason": private, "evidence": {"nested": SECRETS["LLM_API_KEY"]}, "n": 3})
    ctx.telemetry.close()

    def dump(obs):
        return json.dumps([obs.fields, obs.updates, [dump(c) for c in obs.children]], default=str)

    everything = dump(client)
    for value in (*SECRETS.values(), "jane.doe", "98765", "4111111111111111", "abcdef1234567890", "Customer", "payment"):
        assert value not in everything, value
    tool = next(c for c in client.roots[0].children if c.fields["name"].startswith("tool:"))
    assert tool.fields["input"]["query"].startswith("<") and "chars sha256:" in tool.fields["input"]["query"]
    event = next(c for c in client.roots[0].children if c.fields["name"] == "event:note")
    assert event.fields["metadata"]["evidence"] == "<1 fields>" and event.fields["metadata"]["n"] == 3


async def test_content_capture_is_opt_in_and_scrubbed(traced, tmp_path):
    client, _ = traced
    set_tracer(Tracer(client, capture_content=True))
    gateway = make_gateway(FakeLLM("reply to jane.doe@example.com"), tmp_path)
    await gateway.chat_text("s", "mail jane.doe@example.com key sk-live-abcdef1234567890", "extract", "inv-1", CallBudget())
    span = client.roots[0].children[0]
    text = json.dumps([span.fields, span.updates])
    assert "[email]" in text and "[secret]" in text and "jane.doe" not in text and "abcdef1234567890" not in text


def test_scrub_and_argument_summaries():
    assert scrub("mail a.b@c.co or call (555) 123-4567 now") == "mail [email] or call [number] now"
    assert scrub("2026-01-08T11:30:00 stays") == "2026-01-08T11:30:00 stays"
    assert scrub("Bearer abcdefgh12345678 and " + "A" * 40) == "[secret] and [secret]"
    assert scrub("ab " * 100).endswith("…") and len(scrub("ab " * 100)) == 200
    summary = args_summary(
        {"slice": "device:web", "start": "2026-01-08T11:30:00", "query": "who is jane", "top_n": 5, "ids": [1, 2]}
    )
    assert summary["slice"] == "device:web" and summary["start"] == "2026-01-08T11:30:00" and summary["top_n"] == 5
    assert summary["query"].startswith("<11 chars sha256:") and summary["ids"] == "<2 items>"


# ---- the real SDK, offline
async def test_the_real_langfuse_sdk_produces_one_trace_with_children(monkeypatch, tmp_path):
    exporter_module = pytest.importorskip("opentelemetry.sdk.trace.export.in_memory_span_exporter")
    from langfuse import Langfuse

    for name, value in SECRETS.items():
        monkeypatch.setenv(name, value)
    exporter = exporter_module.InMemorySpanExporter()
    client = Langfuse(public_key="pk-lf-test", secret_key="sk-lf-test", host="https://langfuse.invalid", span_exporter=exporter)
    tracer = Tracer(client)
    set_tracer(tracer)
    try:
        gateway = make_gateway(FakeLLM("ok"), tmp_path)
        ctx = context(build_data(tmp_path / "data"))
        store = InvestigationStore(tmp_path / "inv.db")
        store.start("inv-1", "incident-1")
        with tracer.investigation("inv-1"):
            await gateway.chat_text("system", "question", "extract", "inv-1", CallBudget())
            call_tool("mix_vs_rate", {**window(), "dimension": "category"}, ctx)
        ctx.telemetry.close()
        store.claim("inv-1")
        store.finish_incomplete("inv-1", "done")
        tracer.close()
    finally:
        set_tracer(None)
    spans = {s.name: s for s in exporter.get_finished_spans()}
    assert {"investigation", "llm:extract", "tool:mix_vs_rate", "event:incomplete"} <= set(spans)
    assert len({s.context.trace_id for s in spans.values()}) == 1  # one trace
    root = spans["investigation"]
    assert root.parent is None and spans["llm:extract"].parent.span_id == root.context.span_id
    assert spans["tool:mix_vs_rate"].parent.span_id == root.context.span_id
    llm = dict(spans["llm:extract"].attributes)
    assert llm["langfuse.observation.type"] == "generation" and llm["langfuse.observation.model.name"] == "Qwen/Qwen3-8B"
    assert json.loads(llm["langfuse.observation.usage_details"]) == {"input": 10, "output": 5, "total": 15}
    assert dict(spans["tool:mix_vs_rate"].attributes)["langfuse.observation.type"] == "tool"
    blob = json.dumps([dict(s.attributes) for s in spans.values()], default=str)
    assert not any(value in blob for value in (*SECRETS.values(), "pk-lf-test", "sk-lf-test", "question"))


def test_the_trace_hooks_cost_nothing_when_tracing_is_off(tmp_path):
    set_tracer(NoopTracer())
    try:
        ctx = context(build_data(tmp_path / "data"))
        evidence = call_tool("mix_vs_rate", {**window(), "dimension": "category"}, ctx)
        ctx.telemetry.close()
        store = InvestigationStore(tmp_path / "inv.db")
        store.start("inv", "i")
        with sqlite3.connect(tmp_path / "inv.db") as db:
            assert db.execute("SELECT count(*) FROM investigation_events").fetchone()[0] == 1
        assert evidence.status.value == "ok"
    finally:
        set_tracer(None)


def test_a_harness_investigation_ends_its_root_span_when_asked(traced):
    """Without an end the root span is never exported (a trace with no root and no name in the dashboard)."""
    client, tracer = traced
    with tracer.investigation("inv-a", end=True):
        pass
    with tracer.investigation("inv-b"):
        pass
    first, second = client.roots
    assert first.ended and not second.ended
