"""Langfuse tracing (ported from the agentic-ai-capstone line): structure on a fake client, no-op when unset, no secrets."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from rca.obs import NoopTracer, Tracer, build, set_tracer
from rca.obs.sanitize import args_summary, scrub
from rca.obs.tracing import missing_variables

ROOT = Path(__file__).resolve().parents[2]
SECRETS = {"LANGFUSE_SECRET_KEY": "sk-lf-very-secret-1234", "LANGFUSE_PUBLIC_KEY": "pk-lf-public-5678"}
ENV = {"LANGFUSE_BASE_URL": "https://langfuse.example.invalid", **SECRETS}


class FakeObservation:
    """The part of the Langfuse client the tracer uses: observations that record what they were given and their children."""

    def __init__(self, **fields):
        self.fields, self.children, self.updates, self.ended = fields, [], [], False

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

    def flush(self):
        return None


def fast_workflow():
    spec = importlib.util.spec_from_file_location("fast_workflow", ROOT / "tools" / "fast_workflow.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("fast_workflow", module)
    spec.loader.exec_module(module)
    return module


def test_unset_or_partly_set_means_a_clean_no_op():
    assert isinstance(build({}), NoopTracer)
    for missing in ENV:
        assert isinstance(build({k: v for k, v in ENV.items() if k != missing}), NoopTracer), missing
    assert missing_variables({}) == ["LANGFUSE_BASE_URL", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"]
    assert missing_variables(ENV) == []


def test_all_three_variables_build_a_tracer_and_content_is_off_by_default():
    assert build(ENV, client=FakeObservation()).enabled
    assert not build(ENV, client=FakeObservation()).capture_content
    assert build({**ENV, "RCA_TRACE_CONTENT": "1"}, client=FakeObservation()).capture_content


def test_one_investigation_is_one_trace_with_tool_and_llm_spans_and_an_ended_root(tmp_path, monkeypatch):
    """Their offline workflow (real detector, checklist, gateway; scripted model reply) under a fake Langfuse client."""
    for name, value in SECRETS.items():
        monkeypatch.setenv(name, value)
    client = FakeObservation()
    set_tracer(Tracer(client))
    try:
        result = fast_workflow().run(tmp_path)
    finally:
        set_tracer(None)
    roots = [root for root in client.children if root.fields["name"] == "investigation"]
    assert len(roots) == 1 and roots[0].ended  # ended by the terminal store event (here: review requested)
    root = roots[0]
    names = [child.fields["name"] for child in root.children]
    tools = [name for name in names if name.startswith("tool:")]
    llms = [child for child in root.children if child.fields["name"].startswith("llm:")]
    assert len(tools) == result["tool_calls"] and len(llms) == result["model_calls"] == 1
    usage = {k: v for u in llms[0].updates for k, v in (u.get("usage_details") or {}).items()}
    assert usage == {"input": 10, "output": 5, "total": 15}
    assert llms[0].fields["model_parameters"]["max_tokens"] <= 1024
    assert all(child.ended for child in root.children if child.fields.get("as_type") != "event")
    assert "event:review_requested" in names
    blob = json.dumps([root.fields, *[(c.fields, c.updates) for c in root.children]], default=str)
    assert not any(value in blob for value in (*SECRETS.values(), "offline-placeholder"))
    assert all(child.fields.get("input") is None for child in llms)  # no prompt text unless RCA_TRACE_CONTENT=1


def test_a_failing_client_never_disturbs_the_investigation(tmp_path):
    class Broken:
        def start_observation(self, **_):
            raise RuntimeError("langfuse down")

        def flush(self):
            raise RuntimeError("langfuse down")

    set_tracer(Tracer(Broken()))
    try:
        assert fast_workflow().run(tmp_path)["state"] == "awaiting_human_review"
    finally:
        set_tracer(None)


def test_scrub_and_argument_summaries():
    assert scrub("mail a.b@c.co or call (555) 123-4567 now") == "mail [email] or call [number] now"
    assert scrub("Bearer abcdefgh12345678 and " + "A" * 40) == "[secret] and [secret]"
    summary = args_summary({"slice": "device:web", "query": "who is jane", "ids": [1, 2]})
    assert summary["slice"] == "device:web" and summary["query"].startswith("<11 chars sha256:") and summary["ids"] == "<2 items>"


@pytest.mark.parametrize("flag", ["", "0"])
def test_content_capture_needs_exactly_one(flag):
    assert not build({**ENV, "RCA_TRACE_CONTENT": flag}, client=FakeObservation()).capture_content
