"""Single vendor-neutral HTTP door to the configured OpenAI-compatible endpoint."""

import hashlib
import json
import re
from dataclasses import dataclass

import httpx

from rca.core.config import Settings

THINK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
PURPOSE_TOKENS = {
    "hypothesize": 700,
    "next_checks": 400,
    "rank_causes": 1024,
    "extra_checks": 400,
    "explain": 700,
    "other_suspicion": 300,
    "plan_revision": 700,
    "extract": 700,
    "followup_plan": 400,
    "followup_answer": 700,
}


def strip_thinking(text: str) -> str:
    return THINK.sub("", text).strip()


def stable_seed(investigation_id: str, purpose: str, attempt: int) -> int:
    digest = hashlib.sha256(f"{investigation_id}:{purpose}:{attempt}".encode()).digest()
    return int.from_bytes(digest[:4], "big")


@dataclass(frozen=True)
class Reply:
    text: str
    finish_reason: str
    prompt_tokens: int | None
    completion_tokens: int | None


class ModelClient:
    def __init__(self, settings: Settings, *, transport: httpx.AsyncBaseTransport | None = None):
        self.settings = settings
        self.transport = transport

    def _client(self, timeout: float) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=self.transport,
            timeout=timeout,
            verify=self.settings.llm_ca_cert or True,
            headers={"Authorization": f"Bearer {self.settings.llm_api_key}"},
        )

    def payload(
        self,
        system: str,
        user: str,
        purpose: str,
        investigation_id: str,
        attempt: int,
        *,
        structured: bool = False,
        stream: bool = False,
        max_tokens: int | None = None,
    ) -> dict:
        if purpose not in PURPOSE_TOKENS:
            raise ValueError("unknown model purpose")
        tokens = PURPOSE_TOKENS[purpose] if max_tokens is None else max_tokens
        if not 1 <= tokens <= 1024:
            raise ValueError("max_tokens must be between 1 and 1024")
        result = {
            "model": self.settings.llm_model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0,
            "max_tokens": tokens,
            "seed": stable_seed(investigation_id, purpose, attempt),
            "stream": stream,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        if structured:
            result["response_format"] = {"type": "json_object"}
        return result

    async def complete(self, payload: dict, timeout: float = 90) -> Reply:
        async with self._client(timeout) as client:
            response = await client.post(self.settings.llm_base_url + "/chat/completions", json=payload)
            response.raise_for_status()
            data = response.json()
        choice = data["choices"][0]
        usage = data.get("usage") or {}
        return Reply(
            strip_thinking(choice["message"]["content"] or ""),
            choice.get("finish_reason", ""),
            usage.get("prompt_tokens"),
            usage.get("completion_tokens"),
        )

    async def stream(self, payload: dict, timeout: float = 90):
        """Yield chunks from SSE; require both a finish reason and the final event."""
        finished = False
        done = False
        async with (
            self._client(timeout) as client,
            client.stream("POST", self.settings.llm_base_url + "/chat/completions", json=payload) as response,
        ):
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line.startswith("data: "):
                    continue
                if line[6:].strip() == "[DONE]":
                    done = True
                    break
                event = json.loads(line[6:])
                for choice in event.get("choices", []):
                    if choice.get("finish_reason"):
                        finished = True
                    text = choice.get("delta", {}).get("content") or ""
                    if text:
                        yield text
        if not (finished and done):
            raise httpx.RemoteProtocolError("model stream ended without a finish event")

    async def models(self) -> int:
        async with self._client(5) as client:
            response = await client.get(self.settings.llm_base_url + "/models")
            return response.status_code
