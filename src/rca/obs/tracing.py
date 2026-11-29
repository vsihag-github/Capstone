"""Langfuse tracing: one trace per investigation, a span for each LLM call and each tool call, events from the store.

    LANGFUSE_BASE_URL (or the older LANGFUSE_HOST), LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY
        all set: tracing on; any one missing: a clean no-op. The Langfuse dashboard now hands out LANGFUSE_BASE_URL; if both
        hosts are set, LANGFUSE_BASE_URL wins.

The tracer is a small facade over a Langfuse-shaped client (`start_observation`, children by `parent.start_observation`), so tests
use a fake client and the real SDK with an in-memory exporter. Rules:

* it never raises and never blocks the investigation: every call is guarded, the SDK batches and sends in the background;
* a span carries sizes, token counts, statuses, hashes and controlled arguments only (`rca.obs.sanitize`); prompt and reply text
  is attached only when `RCA_TRACE_CONTENT=1`, and then scrubbed; keys are never attached;
* the trace of an investigation is the root span `investigation` (created on first use of its id) with children `llm:<purpose>`
  (generation), `tool:<name>` (tool) and `event:<kind>`; it is ended by `end_investigation`, a terminal store event, or `close`.

TLS verification is the SDK's default and is not changed here.
"""

import contextlib
import contextvars
import json
import logging
import os
from collections import OrderedDict
from collections.abc import Callable, Iterator, Mapping
from typing import Any

from rca.obs.sanitize import args_summary, event_summary, scalar, scrub, short_hash

log = logging.getLogger("rca.obs")
HOST_VARS = ("LANGFUSE_BASE_URL", "LANGFUSE_HOST")  # first one set wins
KEY_VARS = ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY")
ENV = (HOST_VARS[1], *KEY_VARS)  # kept for callers of the old name; use `missing_variables` for the real check
TERMINAL_EVENTS = frozenset(
    {"incomplete", "investigation_completed", "investigation_finished", "report_ready", "failed", "review_requested"}
)
MAX_OPEN = 256  # open investigation traces kept; the oldest is ended when this is exceeded
CURRENT_INVESTIGATION: contextvars.ContextVar[str | None] = contextvars.ContextVar("rca_investigation", default=None)


class _NoSpan:
    def end(self, *args: Any, **kwargs: Any) -> None:
        return None

    def update(self, *args: Any, **kwargs: Any) -> None:
        return None


NO_SPAN = _NoSpan()


class NoopTracer:
    """What every hook talks to when tracing is not configured: nothing happens and nothing is imported."""

    enabled = False

    def begin(self, investigation_id: str, **meta: Any) -> None:
        return None

    def end_investigation(self, investigation_id: str, outcome: str = "") -> None:
        return None

    @contextlib.contextmanager
    def investigation(self, investigation_id: str, *, end: bool = False, **meta: Any) -> Iterator[None]:
        yield

    def llm_start(self, *args: Any, **kwargs: Any) -> _NoSpan:
        return NO_SPAN

    def tool_start(self, *args: Any, **kwargs: Any) -> _NoSpan:
        return NO_SPAN

    def event(self, *args: Any, **kwargs: Any) -> None:
        return None

    def flush(self) -> None:
        return None

    def close(self) -> None:
        return None


class _Guarded:
    """A span handle whose `end` can never raise into the caller."""

    def __init__(self, span: Any, finish: Callable[[Any, dict[str, Any]], None]):
        self.span, self._finish, self._done = span, finish, False

    def end(self, **result: Any) -> None:
        if self._done:
            return
        self._done = True
        try:
            self._finish(self.span, result)
        except Exception:  # noqa: BLE001 - tracing must never break an investigation
            log.debug("trace span end failed", exc_info=True)


class Tracer:
    enabled = True

    def __init__(self, client: Any, *, capture_content: bool = False, content_chars: int = 2000):
        self.client, self.capture_content, self.content_chars = client, capture_content, content_chars
        self._roots: OrderedDict[str, Any] = OrderedDict()

    # ---- the trace of an investigation
    def _root(self, investigation_id: str, **meta: Any) -> Any:
        root = self._roots.get(investigation_id)
        if root is None:
            root = self.client.start_observation(
                name="investigation",
                as_type="span",
                input={"investigation_id": scrub(investigation_id, 80), **event_summary(meta)},  # ids and counts only, no text
                metadata={"investigation_id": scrub(investigation_id, 80), **event_summary(meta)},
            )
            self._roots[investigation_id] = root
            self._record_trace_id(investigation_id, root)
            while len(self._roots) > MAX_OPEN:
                _, oldest = self._roots.popitem(last=False)
                oldest.end()
        else:
            self._roots.move_to_end(investigation_id)
        return root

    def _record_trace_id(self, investigation_id: str, root: Any) -> None:
        """Append `investigation id -> trace id` to the file named by RCA_TRACE_IDS_FILE, so scores can find the trace later."""
        path, trace_id = os.environ.get("RCA_TRACE_IDS_FILE", "").strip(), getattr(root, "trace_id", None)
        if path and trace_id:
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps({"investigation_id": scrub(investigation_id, 80), "trace_id": str(trace_id)}) + "\n")

    def begin(self, investigation_id: str, **meta: Any) -> None:
        self._guard(lambda: self._root(investigation_id, **meta))

    def end_investigation(self, investigation_id: str, outcome: str = "") -> None:
        def run() -> None:
            root = self._roots.pop(investigation_id, None)
            if root is not None:
                if outcome:
                    root.update(output={"outcome": scrub(outcome, 80)})
                root.end()

        self._guard(run)

    @contextlib.contextmanager
    def investigation(self, investigation_id: str, *, end: bool = False, **meta: Any) -> Iterator[None]:
        """Everything traced inside (tool calls included, which carry no id of their own) belongs to this investigation.

        With ``end=True`` the root span is ended when the block exits (the harness path has no store event to end it).
        """
        self.begin(investigation_id, **meta)
        token = CURRENT_INVESTIGATION.set(investigation_id)
        try:
            yield
        finally:
            CURRENT_INVESTIGATION.reset(token)
            if end:
                self.end_investigation(investigation_id)  # a root that is never ended is never exported: the trace has no root

    # ---- spans
    def llm_start(
        self,
        investigation_id: str,
        purpose: str,
        attempt: int,
        *,
        model: str,
        max_tokens: int,
        prompt_tokens: int,
        prompt_text: str = "",
        ladder: tuple = (),
        cache_hit: bool = False,
    ) -> Any:
        def run() -> _Guarded:
            span = self._root(investigation_id).start_observation(
                name=f"llm:{purpose}",
                as_type="generation",
                model=model,
                model_parameters={"max_tokens": max_tokens, "temperature": 0},
                input=scrub(prompt_text, self.content_chars) if self.capture_content and prompt_text else None,
                metadata={
                    "purpose": purpose,
                    "attempt": attempt,
                    "estimated_prompt_tokens": prompt_tokens,
                    "prompt_sha256": short_hash(prompt_text) if prompt_text else None,
                    "guard_ladder": [rung.step for rung in ladder] or None,
                    "cache_hit": cache_hit,
                },
            )
            return _Guarded(span, self._end_llm)

        return self._guard(run, NO_SPAN)

    def _end_llm(self, span: Any, result: Mapping[str, Any]) -> None:
        reply, outcome = result.get("reply"), str(result.get("outcome", "ok"))
        prompt = getattr(reply, "prompt_tokens", None) or result.get("prompt_tokens")
        completion = getattr(reply, "completion_tokens", None)
        usage = {k: v for k, v in (("input", prompt), ("output", completion)) if v is not None}
        if prompt is not None and completion is not None:
            usage["total"] = prompt + completion
        text = getattr(reply, "text", "")
        span.update(
            output=scrub(text, self.content_chars) if self.capture_content and text else None,
            usage_details=usage or None,
            level="DEFAULT" if outcome == "ok" else "ERROR",
            status_message=outcome,
            metadata={
                "outcome": outcome,
                "finish_reason": getattr(reply, "finish_reason", None),
                "queue_ms": round(result.get("queue_ms", 0.0), 1),
                "wire_ms": round(result.get("wire_ms", 0.0), 1),
                "reply_chars": len(text),
                "cache_hit": bool(result.get("cache_hit", False)),
            },
        )
        span.end()

    def tool_start(self, tool: str, args: Mapping[str, Any], investigation_id: str | None = None) -> Any:
        investigation_id = investigation_id or CURRENT_INVESTIGATION.get()
        if investigation_id is None:
            return NO_SPAN

        def run() -> _Guarded:
            span = self._root(investigation_id).start_observation(
                name=f"tool:{tool}", as_type="tool", input=args_summary(dict(args)), metadata={"tool": tool}
            )
            return _Guarded(span, self._end_tool)

        return self._guard(run, NO_SPAN)

    def _end_tool(self, span: Any, result: Mapping[str, Any]) -> None:
        evidence = result.get("evidence")
        status = str(getattr(getattr(evidence, "status", None), "value", "error"))
        span.update(
            output={"summary": scrub(evidence.summary, 300)} if self.capture_content and evidence is not None else None,
            level="DEFAULT" if status == "ok" else "WARNING",
            status_message=status,
            metadata={
                "status": status,
                "n_numbers": len(getattr(evidence, "numbers", {}) or {}),
                "n_sessions": getattr(evidence, "n_sessions", None),
                "provisional": getattr(evidence, "provisional", None),
                "window": list(getattr(evidence, "window", None) or []) or None,
                "as_of": getattr(evidence, "as_of", None),
                "reason": scrub(getattr(evidence, "reason", ""), 120) or None,
            },
        )
        span.end()

    def event(self, investigation_id: str, kind: str, payload: Mapping[str, Any] | None = None) -> None:
        def run() -> None:
            root = self._root(investigation_id)
            root.create_event(name=f"event:{kind}", metadata=event_summary(dict(payload or {})))
            if kind in TERMINAL_EVENTS:
                self.end_investigation(investigation_id, kind)

        self._guard(run)

    def flush(self) -> None:
        self._guard(self.client.flush)

    def close(self) -> None:
        def run() -> None:
            for investigation_id in list(self._roots):
                self.end_investigation(investigation_id)
            self.client.flush()

        self._guard(run)

    @staticmethod
    def _guard(run: Callable[[], Any], default: Any = None) -> Any:
        try:
            return run()
        except Exception:  # noqa: BLE001 - tracing must never break an investigation
            log.debug("tracing call failed", exc_info=True)
            return default


# ---- configuration
_tracer: Tracer | NoopTracer | None = None


def host_from(env: Mapping[str, str] | None = None) -> str:
    """The Langfuse server URL: `LANGFUSE_BASE_URL` if set, else the older `LANGFUSE_HOST`, else an empty string."""
    env = os.environ if env is None else env
    return next((env[name].strip() for name in HOST_VARS if env.get(name, "").strip()), "")


def missing_variables(env: Mapping[str, str] | None = None) -> list[str]:
    """What is still needed, by the name the dashboard uses today (`LANGFUSE_BASE_URL`)."""
    env = os.environ if env is None else env
    missing = [] if host_from(env) else [HOST_VARS[0]]
    return missing + [name for name in KEY_VARS if not env.get(name, "").strip()]


def configured(env: Mapping[str, str] | None = None) -> bool:
    return not missing_variables(env)


def build(env: Mapping[str, str] | None = None, client: Any = None) -> Tracer | NoopTracer:
    """A tracer from the environment: a no-op unless all three LANGFUSE_* variables are set. `client` is for tests."""
    env = os.environ if env is None else env
    if not configured(env):
        return NoopTracer()
    try:
        if client is None:
            from langfuse import Langfuse

            client = Langfuse(
                public_key=env["LANGFUSE_PUBLIC_KEY"].strip(),
                secret_key=env["LANGFUSE_SECRET_KEY"].strip(),
                host=host_from(env),
            )
        chars = env.get("RCA_TRACE_CONTENT_CHARS", "").strip()
        limit = min(max(int(chars), 200), 30000) if chars.isdigit() else 2000  # how much of a prompt or reply is attached
        return Tracer(client, capture_content=env.get("RCA_TRACE_CONTENT", "").strip() == "1", content_chars=limit)
    except Exception:  # noqa: BLE001 - a missing or broken SDK means no tracing, not no investigation
        log.warning("tracing disabled: the Langfuse client could not be created")
        return NoopTracer()


def get_tracer() -> Tracer | NoopTracer:
    global _tracer
    if _tracer is None:
        _tracer = build()
    return _tracer


def set_tracer(tracer: Tracer | NoopTracer | None) -> None:
    """Install a tracer (tests, a harness); None forgets it so the next `get_tracer` reads the environment."""
    global _tracer
    _tracer = tracer


@contextlib.contextmanager
def tool_span(tool: str, args: Mapping[str, Any]) -> Iterator[Callable[[Any], None]]:
    """The hook `call_tool` uses: `with tool_span(name, args) as done: ...; done(evidence)`."""
    span = get_tracer().tool_start(tool, args)
    result: dict[str, Any] = {}
    try:
        yield lambda evidence: result.update(evidence=evidence)
    finally:
        span.end(**result)


def trace_event(investigation_id: str, kind: str, payload: Mapping[str, Any] | None = None) -> None:
    get_tracer().event(investigation_id, kind, payload)


__all__ = ["NoopTracer", "Tracer", "build", "configured", "get_tracer", "set_tracer", "tool_span", "trace_event", "scalar"]
