"""Offline gateway tests: retries, budget, structured validation and secret hygiene."""

import asyncio
import sqlite3

import pytest
from pydantic import BaseModel
from tests.doubles.fake_llm import FakeLLM

from rca.core.config import Settings
from rca.llm.client import ModelClient
from rca.llm.gateway import BudgetExhausted, CallBudget, CallLog, Gateway, ModelOutputInvalid, ModelUnavailable, NotConfigured
from rca.llm.prompt import Part, fit_prompt
from rca.llm.tokens import CHAT_OVERHEAD, count_tokens


class Answer(BaseModel):
    verdict: str


def make_gateway(fake, tmp_path, **kwargs):
    settings = Settings(llm_api_key="do-not-print", llm_base_url="https://example.invalid/v1")
    return Gateway(
        settings,
        client=ModelClient(settings, transport=fake.transport()),
        log=CallLog(tmp_path / "investigator.db"),
        sleep=lambda _: asyncio.sleep(0),
        **kwargs,
    )


@pytest.mark.asyncio
async def test_text_json_stream_and_metadata_log(tmp_path):
    fake = FakeLLM("<think>internal</think>hello", '```json\n{"verdict":"ok"}\n```', "streamed")
    gateway = make_gateway(fake, tmp_path)
    budget = CallBudget()
    assert await gateway.chat_text("system", "user", "extract", "case1", budget) == "hello"
    assert (await gateway.chat_json("system", "user", "extra_checks", "case1", budget, Answer)).verdict == "ok"
    chunks = []
    assert await gateway.chat_stream("system", "user", "case1", budget, on_chunk=chunks.append) == "streamed"
    assert chunks == ["streamed"] and budget.used == 3
    assert fake.requests[1]["response_format"] == {"type": "json_object"}
    assert all(
        1 <= req["max_tokens"] <= 1024 and req["chat_template_kwargs"] == {"enable_thinking": False} for req in fake.requests
    )
    with sqlite3.connect(tmp_path / "investigator.db") as db:
        assert db.execute("SELECT count(*) FROM llm_calls").fetchone()[0] == 3
        assert "do-not-print" not in str(db.execute("SELECT * FROM llm_calls").fetchall())


@pytest.mark.asyncio
async def test_busy_then_success_and_budget(tmp_path):
    fake = FakeLLM(429, 429, "ok")
    gateway = make_gateway(fake, tmp_path)
    budget = CallBudget()
    assert await gateway.chat_text("s", "u", "extract", "case", budget) == "ok"
    assert budget.used == 3 and len(fake.requests) == 3
    budget.limit = 3
    with pytest.raises(BudgetExhausted):
        await gateway.chat_text("s", "u", "extract", "case", budget)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "responses,reason,count",
    [
        ((500, 500), "model unreachable", 2),
        ((401,), "model key rejected", 1),
        ((400,), "model context length rejected", 1),
        ((429, 429, 429), "model busy", 2),
    ],
)
async def test_safe_failures(tmp_path, responses, reason, count):
    fake = FakeLLM(*responses)
    gateway = make_gateway(fake, tmp_path, busy_limit=2)
    with pytest.raises(ModelUnavailable, match=reason):
        await gateway.chat_text("s", "u", "extract", "case", CallBudget())
    assert len(fake.requests) == count


@pytest.mark.asyncio
async def test_malformed_and_truncated_json_retry_counts(tmp_path):
    fake = FakeLLM("not-json", {"text": '{"verdict":"bad"}', "finish_reason": "length"}, '{"verdict":"ok"}')
    gateway = make_gateway(fake, tmp_path)
    budget = CallBudget()
    assert (await gateway.chat_json("s", "u", "extra_checks", "case", budget, Answer)).verdict == "ok"
    assert budget.used == 3
    assert "not-json" in fake.requests[1]["messages"][1]["content"]
    with pytest.raises(BudgetExhausted):
        await gateway.chat_json("s", "u", "extra_checks", "case", CallBudget(limit=0), Answer)
    bad = make_gateway(FakeLLM("bad", "bad", "bad"), tmp_path)
    with pytest.raises(ModelOutputInvalid):
        await bad.chat_json("s", "u", "extra_checks", "case", CallBudget(), Answer)


@pytest.mark.asyncio
async def test_missing_configuration_does_not_call_network(tmp_path):
    fake = FakeLLM("not used")
    settings = Settings()
    gateway = Gateway(settings, client=ModelClient(settings, transport=fake.transport()))
    with pytest.raises(NotConfigured):
        await gateway.chat_text("s", "u", "explain", "case", CallBudget())
    assert fake.requests == []
    assert (await gateway.health())[0] == "not_configured"


def test_prompt_fit_preserves_mandatory():
    text, shortened = fit_prompt([Part("immutable", priority=10, mandatory=True), Part("x" * 10000)], limit=80)
    assert shortened and text.startswith("immutable") and len(text) < 10000
    assert count_tokens(text) + CHAT_OVERHEAD <= 80  # the budget is in tokens, not characters
    with pytest.raises(ValueError, match="mandatory"):
        fit_prompt([Part("x" * 10000, mandatory=True)], limit=10)
