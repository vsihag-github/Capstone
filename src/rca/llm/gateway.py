"""FIFO model gate, safe failures, bounded retries and attempt accounting."""

import asyncio
import json
import re
import sqlite3
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from rca.core.clock import Clock, RealClock
from rca.core.config import Settings
from rca.llm.cache import ReplayMiss, ResponseCache
from rca.llm.client import PURPOSE_TOKENS, ModelClient, Reply, stable_seed, strip_thinking
from rca.llm.guard import PromptTooLarge, Rung, prepare
from rca.llm.prompt import Part
from rca.obs import get_tracer

T = TypeVar("T", bound=BaseModel)
FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL | re.IGNORECASE)


class ModelUnavailable(Exception):
    """Only safe, fixed reasons are exposed to the caller."""


class NotConfigured(ModelUnavailable):
    pass


class BudgetExhausted(ModelUnavailable):
    pass


class PromptRejected(ModelUnavailable):
    """The pre-flight guard refused a request that cannot fit the 8,192-token window. Nothing was sent; sizes only."""


class ReplayUnavailable(ModelUnavailable):
    """Replay mode has no recorded reply for this request (the prompt or its settings changed). Nothing was sent."""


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


# Columns added after the first schema. `CallLog` adds any that are missing to an existing table and keeps its rows.
LATER_COLUMNS = {
    "max_tokens": "INTEGER",  # the output room asked for, after the pre-flight guard
    "ladder": "TEXT",  # JSON list of the guard's rungs (trim_parts, shrink_max_tokens, reject); NULL when the prompt fit
    "cache_hit": "INTEGER NOT NULL DEFAULT 0",  # 1: the reply came from the response cache; never take latency from such a row
}


class CallLog:
    """Append metadata only. The schema is ready for the investigator store in step 8."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS llm_calls (
                id INTEGER PRIMARY KEY, investigation_id TEXT NOT NULL, purpose TEXT NOT NULL,
                attempt INTEGER NOT NULL, estimated_prompt_tokens INTEGER NOT NULL,
                prompt_tokens INTEGER, completion_tokens INTEGER, queue_ms REAL NOT NULL,
                wire_ms REAL NOT NULL, outcome TEXT NOT NULL)""")
            present = {row[1] for row in db.execute("PRAGMA table_info(llm_calls)")}
            for name, kind in LATER_COLUMNS.items():
                if name not in present:
                    db.execute(f"ALTER TABLE llm_calls ADD COLUMN {name} {kind}")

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
        max_tokens: int | None = None,
        ladder: Sequence[Rung] = (),
        cache_hit: bool = False,
    ):
        with sqlite3.connect(self.path) as db:
            db.execute(
                """INSERT INTO llm_calls(investigation_id, purpose, attempt, estimated_prompt_tokens,
                prompt_tokens, completion_tokens, queue_ms, wire_ms, outcome, max_tokens, ladder, cache_hit)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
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
                    max_tokens,
                    json.dumps([rung.as_dict() for rung in ladder]) if ladder else None,
                    int(cache_hit),
                ),
            )

    def latencies(self) -> list[float]:
        """The wire time (ms) of every call that reached the endpoint and succeeded; cache hits are never in a latency sample."""
        with sqlite3.connect(self.path) as db:
            return [
                row[0] for row in db.execute("SELECT wire_ms FROM llm_calls WHERE outcome = 'ok' AND cache_hit = 0 ORDER BY id")
            ]


class Gateway:
    def __init__(
        self,
        settings: Settings,
        *,
        client: ModelClient | None = None,
        log: CallLog | None = None,
        cache: ResponseCache | None = None,
        timeout: float = 90,
        busy_limit: float = 60,
        sleep=asyncio.sleep,
        clock=time.monotonic,
        wall_clock: Clock | None = None,
    ):
        self.settings = settings
        self.client = client or ModelClient(settings)
        self.log, self.cache = log, cache
        self.timeout, self.busy_limit = timeout, busy_limit
        self.sleep, self.clock = sleep, clock
        self.wall_clock = wall_clock or RealClock()
        self._lock = asyncio.Lock()
        self._waiting = 0
        self._health: tuple[str, datetime, float] | None = None

    def queue_depth(self) -> int:
        return self._waiting

    def _configured(self):
        if not self.settings.llm_configured:
            raise NotConfigured("language model not configured")

    def _preflight(
        self, system: str, user: "str | Sequence[Part]", purpose: str, investigation_id: str, attempt: int, wanted: int | None
    ):
        """The request that may be sent: trimmed down the guard's ladder if it would not fit, else rejected (logged)."""
        if purpose not in PURPOSE_TOKENS:
            raise ValueError("unknown model purpose")
        tokens = PURPOSE_TOKENS[purpose] if wanted is None else wanted
        if not 1 <= tokens <= 1024:
            raise ValueError("max_tokens must be between 1 and 1024")
        try:
            return prepare(system, user, tokens)
        except PromptTooLarge as exc:
            if self.log:
                self.log.write(
                    investigation_id,
                    purpose,
                    attempt,
                    exc.rung.before,
                    None,
                    0,
                    0,
                    "prompt_too_large",
                    max_tokens=tokens,
                    ladder=(exc.rung,),
                )
            raise PromptRejected(str(exc)) from None

    async def _attempt(
        self,
        system: str,
        user: "str | Sequence[Part]",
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
        prepared = self._preflight(system, user, purpose, investigation_id, attempt, max_tokens)
        payload = self.client.payload(
            prepared.system,
            prepared.user,
            purpose,
            investigation_id,
            attempt,
            structured=structured,
            stream=stream,
            max_tokens=prepared.max_tokens,
        )
        cache_key = self.cache.key(payload) if self.cache and self.cache.mode != "off" else None
        if cache_key:  # a hit costs no call, no queue and no budget; replay mode never goes past this point
            looked = self.clock()
            try:
                hit = self.cache.get(payload, cache_key)
            except ReplayMiss as exc:
                raise ReplayUnavailable(str(exc)) from None
            if hit:
                if on_chunk and stream and hit.text:
                    on_chunk(hit.text)
                get_tracer().llm_start(
                    investigation_id, purpose, attempt, model=payload["model"], max_tokens=prepared.max_tokens,
                    prompt_tokens=prepared.prompt_tokens, ladder=prepared.rungs, cache_hit=True,
                ).end(reply=hit, outcome="ok", cache_hit=True)  # fmt: skip
                if self.log:
                    self.log.write(
                        investigation_id, purpose, attempt, prepared.prompt_tokens, hit, 0, (self.clock() - looked) * 1000, "ok",
                        max_tokens=prepared.max_tokens, ladder=prepared.rungs, cache_hit=True,
                    )  # fmt: skip
                return hit
        self._configured()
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
                    span = get_tracer().llm_start(
                        investigation_id, purpose, attempt, model=payload["model"], max_tokens=prepared.max_tokens,
                        prompt_tokens=prepared.prompt_tokens, prompt_text=prepared.user, ladder=prepared.rungs,
                    )  # fmt: skip
                    start = self.clock()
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
                        if cache_key:
                            self.cache.put(payload, reply, investigation_id, purpose, cache_key)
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
                        span.end(
                            reply=reply, outcome=outcome, prompt_tokens=prepared.prompt_tokens, queue_ms=queue_ms,
                            wire_ms=(self.clock() - start) * 1000,
                        )  # fmt: skip
                        if self.log:
                            self.log.write(
                                investigation_id,
                                purpose,
                                attempt,
                                prepared.prompt_tokens,
                                reply,
                                queue_ms,
                                (self.clock() - start) * 1000,
                                outcome,
                                max_tokens=prepared.max_tokens,
                                ladder=prepared.rungs,
                            )
                    attempt += 1
                    payload["seed"] = stable_seed(investigation_id, purpose, attempt)
                    queue_ms = 0
        finally:
            self._waiting -= 1

    async def chat_text(
        self, system: str, user: "str | Sequence[Part]", purpose: str, investigation_id: str, budget: CallBudget, **kwargs
    ) -> str:
        return (
            await self._attempt(system, user, purpose, investigation_id, 1, budget, structured=False, stream=False, **kwargs)
        ).text

    async def chat_guided(
        self, system: str, user: "str | Sequence[Part]", purpose: str, investigation_id: str, budget: CallBudget, *,
        attempt: int = 1, max_tokens: int | None = None,
    ) -> Reply:  # fmt: skip
        """One guided-JSON request (`response_format` json_object), returned unvalidated: the agent validates it with
        `rca.safety.jsonfix` and decides itself whether to spend its single repair (`chat_json` allows two re-asks)."""
        return await self._attempt(
            system, user, purpose, investigation_id, attempt, budget, structured=True, stream=False, max_tokens=max_tokens
        )

    async def chat_json(
        self,
        system: str,
        user: "str | Sequence[Part]",
        purpose: str,
        investigation_id: str,
        budget: CallBudget,
        schema: type[T],
        **kwargs,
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
                note = (
                    f"\nPrevious reply ({reply.text[:300]}) was invalid: {str(exc)[:300]}. Return JSON only, shorter if cut off."
                )
                user = user + note if isinstance(user, str) else [*user, Part(note, mandatory=True)]
        raise AssertionError("unreachable")

    async def chat_stream(
        self, system: str, user: "str | Sequence[Part]", investigation_id: str, budget: CallBudget, *, on_chunk, **kwargs
    ) -> str:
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
