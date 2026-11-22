"""Concurrency and failure boundaries for the model gateway, with no external key."""

import asyncio

import pytest
from tests.doubles.fake_llm import FakeLLM

from rca.core.config import Settings
from rca.llm.client import ModelClient, Reply, stable_seed
from rca.llm.gateway import CallBudget, Gateway, ModelUnavailable
from rca.llm.prompt import Part, fit_prompt
from rca.llm.tokens import CHAT_OVERHEAD, count_tokens


class StalledClient(ModelClient):
    def __init__(self):
        super().__init__(Settings(llm_api_key="secret", llm_base_url="https://example.invalid/v1"))
        self.calls = 0

    async def complete(self, payload, timeout=90):
        self.calls += 1
        await asyncio.sleep(0.1)
        return Reply("ok", "stop", 5, 1)


@pytest.mark.asyncio
async def test_timeout_retries_once_and_accounts_for_both_attempts():
    client = StalledClient()
    gateway = Gateway(client.settings, client=client, timeout=0.001)
    budget = CallBudget()
    with pytest.raises(ModelUnavailable, match="model not responding"):
        await gateway.chat_text("s", "u", "extract", "case", budget)
    assert client.calls == budget.used == 2


@pytest.mark.asyncio
async def test_fifo_waiters_emit_event_and_share_the_one_request_slot():
    entered = asyncio.Event()
    release = asyncio.Event()
    order = []

    class QueuedClient(StalledClient):
        async def complete(self, payload, timeout=90):
            self.calls += 1
            order.append(payload["messages"][1]["content"])
            entered.set()
            await release.wait()
            return Reply("done", "stop", 5, 1)

    client = QueuedClient()
    gateway = Gateway(client.settings, client=client)
    first = asyncio.create_task(gateway.chat_text("s", "one", "extract", "case", CallBudget()))
    await entered.wait()
    events = []
    second = asyncio.create_task(gateway.chat_text("s", "two", "extract", "case", CallBudget(), on_wait=events.append))
    await asyncio.sleep(0)
    assert gateway.queue_depth() == 2 and events == ["waiting_for_model"]
    release.set()
    assert await asyncio.gather(first, second) == ["done", "done"]
    assert order == ["one", "two"] and gateway.queue_depth() == 0


@pytest.mark.asyncio
async def test_authentication_error_does_not_leak_key(tmp_path):
    fake = FakeLLM(401)
    settings = Settings(llm_api_key="needle-secret", llm_base_url="https://example.invalid/v1")
    gateway = Gateway(settings, client=ModelClient(settings, transport=fake.transport()))
    with pytest.raises(ModelUnavailable) as error:
        await gateway.chat_text("s", "u", "extract", "case", CallBudget())
    assert str(error.value) == "model key rejected" and "needle-secret" not in str(error.value)
    assert "needle-secret" not in str(fake.requests)


@pytest.mark.asyncio
async def test_health_is_cached_and_uses_models_endpoint():
    fake = FakeLLM("unused")
    settings = Settings(llm_api_key="secret", llm_base_url="https://example.invalid/v1")
    gateway = Gateway(settings, client=ModelClient(settings, transport=fake.transport()))
    assert (await gateway.health())[0] == "ok"
    assert await gateway.health() == gateway._health[:2]
    assert fake.requests == []


def test_seed_and_prompt_fit_account_for_separators():
    assert stable_seed("a", "extract", 1) == stable_seed("a", "extract", 1)
    assert stable_seed("a", "extract", 1) != stable_seed("a", "extract", 2)
    # The limit must leave room for the chat-template overhead. The test must hold with and without the Qwen tokenizer installed
    # (without it the counter over-counts, newlines included), so it asserts on the counter the code itself uses.
    limit = 40
    result, shortened = fit_prompt([Part("mandatory", mandatory=True), Part("a" * 200)], limit=limit)
    assert shortened and count_tokens(result) + CHAT_OVERHEAD <= limit
