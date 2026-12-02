"""FIFO model gate, safe failures, bounded retries and attempt accounting."""

import asyncio
import json
import re
import sqlite3
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TypeVar
from urllib.parse import urlsplit, urlunsplit

import httpx
from pydantic import BaseModel, ValidationError

from rca.core.clock import Clock, RealClock
from rca.core.config import Settings
from rca.llm.client import ModelClient, Reply, stable_seed, strip_thinking
from rca.llm.langfuse import Langfuse
from rca.rag.index import estimate_tokens

T = TypeVar("T", bound=BaseModel)
FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL | re.IGNORECASE)


class ModelUnavailable(Exception):
    """Only safe, fixed reasons are exposed to the caller."""


class NotConfigured(ModelUnavailable):
    pass


class BudgetExhausted(ModelUnavailable):
    pass


class ModelOutputInvalid(Exception):
    pass


@dataclass
class CallBudget:
    limit: int = 12
    used: int = 0

    def consume(self):
        if self.used >= self.limit:
            raise BudgetExhausted("model call budget exhausted")
        self.used += 1


def safe_exchange(value: object, secret: str = "") -> str:
    """Bound and redact stored HTTP bodies; never persist authorization headers."""
    text = json.dumps(value, ensure_ascii=True) if not isinstance(value, str) else value
    if secret:
        text = text.replace(secret, "[redacted]")
    text = re.sub(r"(?i)(bearer\s+)[^\s\"']+", r"\1[redacted]", text)
    text = re.sub(r"(?i)(sk-[a-z0-9_-]{8,})", "[redacted]", text)
    text = re.sub(
        r'(?i)("(?:api[_-]?key|password|secret|token)"\s*:\s*)"[^"]*"',
        r'\1"[redacted]"', text,
    )
    text = re.sub(r'(?i)(\b(?:api[_-]?key|password|token)\s*[=:]\s*)[^\s,;"}]+', r'\1[redacted]', text)
    text = re.sub(r'(?i)([?&](?:api[_-]?key|password|token)=)[^\s&"}]+', r'\1[redacted]', text)
    return text[:32768] + ("\n[truncated]" if len(text) > 32768 else "")


def safe_base_url(url: str) -> str:
    """Exclude URL credentials, query, fragment, and potentially secret path segments."""
    parsed = urlsplit(url)
    host = parsed.hostname or ""
    if parsed.port:
        host += f":{parsed.port}"
    path = parsed.path if not re.search(r"(?i)(key|token|secret|password|sk-)", parsed.path) else "/[redacted]"
    return urlunsplit((parsed.scheme, host, path, "", ""))


class CallLog:
    """Append call metadata and redacted exchanges to the investigation event trace when available."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS llm_calls (
                id INTEGER PRIMARY KEY, investigation_id TEXT NOT NULL, purpose TEXT NOT NULL,
                attempt INTEGER NOT NULL, estimated_prompt_tokens INTEGER NOT NULL,
                prompt_tokens INTEGER, completion_tokens INTEGER, queue_ms REAL NOT NULL,
                wire_ms REAL NOT NULL, outcome TEXT NOT NULL)""")

    def mark_invalid(self, investigation_id: str, purpose: str, attempt: int) -> None:
        with sqlite3.connect(self.path) as db:
            db.execute(
                """UPDATE llm_calls SET outcome = 'invalid_output' WHERE id = (
                SELECT max(id) FROM llm_calls WHERE investigation_id = ? AND purpose = ? AND attempt = ?)""",
                (investigation_id, purpose, attempt),
            )

    def write(
        self,
        investigation_id: str,
        purpose: str,
        attempt: int,
        estimated: int,
        reply: Reply | None,
        queue_ms: float,
        wire_ms: float,
        outcome: str,
        *,
        request: dict | None = None,
        base_url: str = "",
        secret: str = "",
    ):
        with sqlite3.connect(self.path) as db:
            db.execute(
                """INSERT INTO llm_calls(investigation_id, purpose, attempt, estimated_prompt_tokens,
                prompt_tokens, completion_tokens, queue_ms, wire_ms, outcome) VALUES (?,?,?,?,?,?,?,?,?)""",
                (
                    investigation_id,
                    purpose,
                    attempt,
                    estimated,
                    reply.prompt_tokens if reply else None,
                    reply.completion_tokens if reply else None,
                    queue_ms,
                    wire_ms,
                    outcome,
                ),
            )
            if request is not None and db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='investigation_events'"
            ).fetchone():
                exchange = {
                    "purpose": purpose, "attempt": attempt, "outcome": outcome,
                    "base_url": safe_base_url(base_url),
                    "request": safe_exchange(request, secret),
                    "response": safe_exchange(reply.text, secret) if reply else None,
                }
                db.execute(
                    "INSERT INTO investigation_events(time,scope,scope_id,type,payload) VALUES (?,?,?,?,?)",
                    (datetime.now(UTC).isoformat(), "investigation", investigation_id, "model_http_exchange",
                     json.dumps(exchange)),
                )


class Gateway:
    def __init__(
        self,
        settings: Settings,
        *,
        client: ModelClient | None = None,
        log: CallLog | None = None,
        timeout: float = 90,
        busy_limit: float = 60,
        sleep=asyncio.sleep,
        clock=time.monotonic,
        wall_clock: Clock | None = None,
        langfuse: Langfuse | None = None,
    ):
        self.settings = settings
        self.client = client or ModelClient(settings)
        self.log = log
        self.timeout, self.busy_limit = timeout, busy_limit
        self.sleep, self.clock = sleep, clock
        self.wall_clock = wall_clock or RealClock()
        self.langfuse = langfuse if langfuse is not None else Langfuse.from_env()
        self._lock = asyncio.Lock()
        self._waiting = 0
        self._health: tuple[str, datetime, float] | None = None

    def queue_depth(self) -> int:
        return self._waiting

    def _configured(self):
        if not self.settings.llm_configured:
            raise NotConfigured("language model not configured")

    async def _attempt(
        self,
        system: str,
        user: str,
        purpose: str,
        investigation_id: str,
        attempt: int,
        budget: CallBudget,
        *,
        structured: bool,
        stream: bool,
        on_wait=None,
        on_chunk=None,
        max_tokens: int | None = None,
    ) -> Reply:
        self._configured()
        payload = self.client.payload(
            system, user, purpose, investigation_id, attempt, structured=structured, stream=stream, max_tokens=max_tokens
        )
        wait_start = self.clock()
        self._waiting += 1
        if self._lock.locked() and on_wait:
            on_wait("waiting_for_model")
        try:
            async with self._lock:
                queue_ms = (self.clock() - wait_start) * 1000
                busy_wait = 0.0
                transient_retries = timeout_retries = 0
                while True:
                    budget.consume()
                    start = self.clock()
                    started_at = self.wall_clock.now()
                    reply = None
                    outcome = "ok"
                    try:
                        if stream:
                            pieces = []
                            # Keep the lock through the entire stream. Never send raw thinking text to callbacks.
                            async with asyncio.timeout(self.timeout):
                                async for chunk in self.client.stream(payload, timeout=self.timeout):
                                    pieces.append(chunk)
                            text = strip_thinking("".join(pieces))
                            if on_chunk and text:
                                on_chunk(text)
                            reply = Reply(text, "stop", None, None)
                        else:
                            reply = await asyncio.wait_for(self.client.complete(payload, self.timeout), self.timeout)
                        return reply
                    except asyncio.CancelledError:
                        outcome = "cancelled"
                        raise
                    except (TimeoutError, httpx.TimeoutException):
                        outcome = "timeout"
                        timeout_retries += 1
                        if timeout_retries > 1:
                            raise ModelUnavailable("model not responding") from None
                    except httpx.HTTPStatusError as exc:
                        code = exc.response.status_code
                        if code == 429:
                            outcome = "busy"
                            pause = min(2 ** min(attempt, 3), 8)
                            if busy_wait + pause > self.busy_limit:
                                raise ModelUnavailable("model busy") from None
                            busy_wait += pause
                            await self.sleep(pause)
                        elif code in (401, 403):
                            outcome = "key_rejected"
                            raise ModelUnavailable("model key rejected") from None
                        elif code == 400:
                            outcome = "context_error"
                            raise ModelUnavailable("model context length rejected") from None
                        elif code >= 500:
                            outcome = "unreachable"
                            transient_retries += 1
                            if transient_retries > 1:
                                raise ModelUnavailable("model unreachable") from None
                            await self.sleep(2)
                        else:
                            outcome = "unreachable"
                            raise ModelUnavailable("model unreachable") from None
                    except (httpx.RequestError, ValueError, KeyError, IndexError):
                        outcome = "unreachable"
                        transient_retries += 1
                        if transient_retries > 1:
                            raise ModelUnavailable("model unreachable") from None
                        await self.sleep(2)
                    finally:
                        if self.log:
                            self.log.write(
                                investigation_id,
                                purpose,
                                attempt,
                                estimate_tokens(system + user),
                                reply,
                                queue_ms,
                                (self.clock() - start) * 1000,
                                outcome,
                                request=payload, base_url=self.settings.llm_base_url, secret=self.settings.llm_api_key,
                            )
                        if self.langfuse:
                            await self.langfuse.record(
                                investigation_id=investigation_id, purpose=purpose, attempt=attempt,
                                model=self.settings.llm_model, outcome=outcome, start=started_at,
                                end=self.wall_clock.now(), prompt_tokens=reply.prompt_tokens if reply else None,
                                completion_tokens=reply.completion_tokens if reply else None,
                                queue_ms=queue_ms, wire_ms=(self.clock() - start) * 1000,
                            )
                    attempt += 1
                    payload["seed"] = stable_seed(investigation_id, purpose, attempt)
                    queue_ms = 0
        finally:
            self._waiting -= 1

    async def chat_text(self, system: str, user: str, purpose: str, investigation_id: str, budget: CallBudget, **kwargs) -> str:
        return (
            await self._attempt(system, user, purpose, investigation_id, 1, budget, structured=False, stream=False, **kwargs)
        ).text

    async def chat_json(
        self, system: str, user: str, purpose: str, investigation_id: str, budget: CallBudget, schema: type[T], **kwargs
    ) -> T:
        for attempt in range(1, 4):
            reply = await self._attempt(
                system, user, purpose, investigation_id, attempt, budget, structured=True, stream=False, **kwargs
            )
            try:
                if reply.finish_reason == "length":
                    raise ValueError("answer was cut off; use a shorter answer")
                text = strip_thinking(reply.text)
                match = FENCE.fullmatch(text)
                return schema.model_validate_json(match[1] if match else text)
            except (ValueError, ValidationError) as exc:
                if self.log:
                    self.log.mark_invalid(investigation_id, purpose, attempt)
                if attempt == 3:
                    raise ModelOutputInvalid("model returned invalid structured output") from None
                user += (
                    f"\nPrevious reply ({reply.text[:300]}) was invalid: {str(exc)[:300]}. Return JSON only, shorter if cut off."
                )
        raise AssertionError("unreachable")

    async def chat_stream(self, system: str, user: str, investigation_id: str, budget: CallBudget, *, on_chunk, **kwargs) -> str:
        reply = await self._attempt(
            system, user, "explain", investigation_id, 1, budget, structured=False, stream=True, on_chunk=on_chunk, **kwargs
        )
        return reply.text

    async def health(self) -> tuple[str, datetime]:
        now = self.clock()
        if self._health and (now - self._health[2] < 30 or self._lock.locked()):
            return self._health[:2]
        if self._lock.locked():
            return "busy", self.wall_clock.now()
        checked = self.wall_clock.now()
        if not self.settings.llm_configured:
            status = "not_configured"
        else:
            try:
                code = await self.client.models()
                status = {200: "ok", 429: "busy", 401: "key_rejected", 403: "key_rejected"}.get(code, "unreachable")
            except (httpx.RequestError, httpx.TimeoutException):
                status = "unreachable"
        self._health = (status, checked, now)
        return status, checked
