"""Minimal OpenAI-compatible chat client for offline corpus generation (not the investigator's gateway).

Configuration comes from the environment only; the key is never written to a file, a log line or an error message:
    CORPUS_LLM_URL           full chat-completions URL, e.g. http://<ip>/v1/chat/completions
    CORPUS_LLM_MODEL         model name
    CORPUS_LLM_KEY           bearer token
    CORPUS_LLM_HOST          optional Host header for gateways that route by name
    CORPUS_LLM_CA_CERT       optional CA bundle path (https only)
    CORPUS_LLM_MIN_INTERVAL  optional minimum seconds between requests (default 1.0), to stay under rate limits
"""

import json
import os
import re
import time
from collections.abc import Mapping
from typing import Protocol

import httpx

REQUIRED = ("CORPUS_LLM_URL", "CORPUS_LLM_MODEL", "CORPUS_LLM_KEY")
FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
RETRY_STATUS = {429, 500, 502, 503, 504}
MAX_WAIT_SECONDS = 120  # never sleep longer than this for a single retry, even if the server asks for more


class Chat(Protocol):
    model: str

    def complete(self, system: str, user: str, *, temperature: float, max_tokens: int) -> str: ...


class NotConfigured(RuntimeError):
    pass


def parse_json(text: str) -> dict:
    """Models wrap JSON in fences or add a sentence around it; accept the outermost object and nothing else."""
    cleaned = FENCE.sub("", text.strip())
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in the reply")
    value = json.loads(cleaned[start : end + 1])
    if not isinstance(value, dict):
        raise ValueError("reply JSON is not an object")
    return value


def retry_delay(attempt: int, retry_after: str | None) -> float:
    """Honour the server's Retry-After (seconds); otherwise back off 5, 10, 20, 40 ... seconds."""
    try:
        if retry_after is not None:
            return min(max(float(retry_after), 1.0), MAX_WAIT_SECONDS)
    except ValueError:
        pass
    return min(5.0 * 2**attempt, 60.0)


class ChatClient:
    def __init__(
        self, url: str, model: str, key: str, *, host: str = "", ca_cert: str = "", timeout: float = 120,
        retries: int = 6, min_interval: float = 1.0,
    ):
        self.url, self.model, self.timeout, self.retries, self.min_interval = url, model, timeout, retries, min_interval
        self._headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        if host:
            self._headers["Host"] = host
        self._verify: str | bool = ca_cert or True
        self._last_request = 0.0

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "ChatClient":
        env = os.environ if environ is None else environ
        missing = [name for name in REQUIRED if not env.get(name, "").strip()]
        if missing:
            raise NotConfigured(f"set these environment variables first: {', '.join(missing)}")
        try:
            interval = float(env.get("CORPUS_LLM_MIN_INTERVAL", "").strip() or 1.0)
        except ValueError:
            raise NotConfigured("CORPUS_LLM_MIN_INTERVAL must be a number of seconds") from None
        return cls(
            env["CORPUS_LLM_URL"].strip(), env["CORPUS_LLM_MODEL"].strip(), env["CORPUS_LLM_KEY"].strip(),
            host=env.get("CORPUS_LLM_HOST", "").strip(), ca_cert=env.get("CORPUS_LLM_CA_CERT", "").strip(),
            min_interval=interval,
        )

    def _pace(self) -> None:
        wait = self._last_request + self.min_interval - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last_request = time.monotonic()

    def complete(self, system: str, user: str, *, temperature: float = 0.7, max_tokens: int = 4096) -> str:
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": temperature,
            "max_tokens": max_tokens,  # reasoning models spend part of this budget thinking; keep it generous
            "response_format": {"type": "json_object"},
        }
        for attempt in range(self.retries + 1):
            self._pace()
            try:
                response = httpx.post(self.url, json=payload, headers=self._headers, timeout=self.timeout, verify=self._verify)
                if response.status_code in RETRY_STATUS and attempt < self.retries:
                    time.sleep(retry_delay(attempt, response.headers.get("Retry-After")))
                    continue
                response.raise_for_status()
                return response.json()["choices"][0]["message"]["content"] or ""
            except httpx.TransportError as error:
                if attempt == self.retries:
                    raise RuntimeError(f"model endpoint unreachable ({type(error).__name__})") from None
                time.sleep(min(2**attempt, 30))
            except httpx.HTTPStatusError as error:  # status only: the body or headers could echo credentials
                code = error.response.status_code
                raise RuntimeError(f"model endpoint returned HTTP {code}" + (" (rate limited)" if code == 429 else "")) from None
        raise RuntimeError("model endpoint kept failing")
