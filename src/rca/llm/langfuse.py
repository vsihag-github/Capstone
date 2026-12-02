"""Optional metadata-only Langfuse export over OpenTelemetry; never exports prompts, responses or credentials.

Each model attempt becomes one complete OTLP span marked as a Langfuse *generation*. Langfuse Cloud stopped accepting
traces on its old ingestion API on 2026-11-16; OTLP/HTTP is the supported path (https://langfuse.com/integrations/native/opentelemetry).
"""

import json
import logging
import os
from datetime import UTC, datetime
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

LOGGER = logging.getLogger(__name__)

TRACES_PATH = "/api/public/otel/v1/traces"
INGESTION_VERSION = "4"  # Langfuse's observations-first data model; the header selects it
TRACE_NAME = "rca-investigation"
SPAN_KIND_CLIENT, STATUS_OK, STATUS_ERROR = 3, 1, 2  # OTLP enum values


def _text(key: str, value: object) -> dict:
    return {"key": key, "value": {"stringValue": str(value)}}


def _unix_nanos(moment: datetime) -> str:
    return str(int(moment.astimezone(UTC).timestamp() * 1_000_000_000))


class Langfuse:
    def __init__(self, host: str, public_key: str, secret_key: str, *, transport: httpx.AsyncBaseTransport | None = None):
        parsed = urlsplit(host)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
                or parsed.query or parsed.fragment or parsed.path.rstrip("/")):
            raise ValueError("the Langfuse URL must be an HTTPS origin without credentials, path or query")
        self.host = host.rstrip("/")
        self.public_key, self.secret_key = public_key, secret_key
        self.transport = transport
        self._traces: dict[str, str] = {}

    @classmethod
    def from_env(cls) -> "Langfuse | None":
        public, secret = os.getenv("LANGFUSE_PUBLIC_KEY", ""), os.getenv("LANGFUSE_SECRET_KEY", "")
        if not (public and secret):
            return None
        # LANGFUSE_BASE_URL is Langfuse's own name for this setting; LANGFUSE_HOST is the older one and still works.
        # The region matters: a US key sent to the EU default is rejected with 401.
        host = os.getenv("LANGFUSE_BASE_URL") or os.getenv("LANGFUSE_HOST") or "https://cloud.langfuse.com"
        try:
            client = cls(host, public, secret)
        except ValueError:
            LOGGER.warning("Langfuse disabled: LANGFUSE_BASE_URL (or LANGFUSE_HOST) is not a plain HTTPS origin")
            return None
        LOGGER.info("Langfuse metadata export enabled for %s", urlsplit(client.host).hostname)
        return client

    def _span(self, trace_id: str, *, investigation_id: str, purpose: str, attempt: int, model: str, outcome: str,
              start: datetime, end: datetime, prompt_tokens: int | None, completion_tokens: int | None,
              queue_ms: float, wire_ms: float) -> dict:
        ok = outcome == "ok"
        attributes = [
            _text("langfuse.observation.type", "generation"),
            _text("langfuse.observation.model.name", model),
            _text("langfuse.observation.level", "DEFAULT" if ok else "ERROR"),
            # Trace-wide context is repeated on every span: there is no separate trace record to carry it.
            _text("langfuse.trace.name", TRACE_NAME),
            _text("langfuse.trace.metadata.investigation_id", investigation_id),
            _text("langfuse.observation.metadata.investigation_id", investigation_id),
            _text("langfuse.observation.metadata.attempt", attempt),
            _text("langfuse.observation.metadata.outcome", outcome),
            _text("langfuse.observation.metadata.queue_ms", round(queue_ms, 2)),
            _text("langfuse.observation.metadata.wire_ms", round(wire_ms, 2)),
        ]
        if prompt_tokens is not None or completion_tokens is not None:
            usage = {"input": prompt_tokens or 0, "output": completion_tokens or 0}
            attributes.append(_text("langfuse.observation.usage_details", json.dumps(usage)))
        return {
            "traceId": trace_id, "spanId": uuid4().hex[:16], "name": purpose, "kind": SPAN_KIND_CLIENT,
            "startTimeUnixNano": _unix_nanos(start), "endTimeUnixNano": _unix_nanos(end),
            "attributes": attributes,
            "status": {"code": STATUS_OK} if ok else {"code": STATUS_ERROR, "message": outcome},
        }

    async def record(self, *, investigation_id: str, purpose: str, attempt: int, model: str,
                     outcome: str, start: datetime, end: datetime, prompt_tokens: int | None,
                     completion_tokens: int | None, queue_ms: float, wire_ms: float) -> None:
        """A failed telemetry export cannot change an investigation or leak model content."""
        # One random trace per investigation within this process; never collide across demo directories.
        trace_id = self._traces.setdefault(investigation_id, uuid4().hex)
        span = self._span(trace_id, investigation_id=investigation_id, purpose=purpose, attempt=attempt, model=model,
                          outcome=outcome, start=start, end=end, prompt_tokens=prompt_tokens,
                          completion_tokens=completion_tokens, queue_ms=queue_ms, wire_ms=wire_ms)
        payload = {"resourceSpans": [{
            "resource": {"attributes": [_text("service.name", "rca-shop-investigator")]},
            "scopeSpans": [{"scope": {"name": "rca.llm.langfuse"}, "spans": [span]}],
        }]}
        try:
            async with httpx.AsyncClient(transport=self.transport, timeout=1.5, trust_env=False,
                                         auth=(self.public_key, self.secret_key),
                                         headers={"x-langfuse-ingestion-version": INGESTION_VERSION}) as client:
                response = await client.post(f"{self.host}{TRACES_PATH}", json=payload)
                response.raise_for_status()
                # OTLP answers 200 even when it drops spans; the count is the only sign.
                rejected = ((response.json() or {}).get("partialSuccess") or {}).get("rejectedSpans")
                if rejected and int(rejected) > 0:
                    LOGGER.warning("Langfuse rejected %s span(s); local investigation continues", rejected)
        except (httpx.HTTPError, ValueError) as exc:
            # The status tells a wrong region or key (401) from an outage; it never contains a credential.
            status = getattr(getattr(exc, "response", None), "status_code", None)
            LOGGER.warning("Langfuse metadata export failed (%s); local investigation continues",
                           f"HTTP {status}" if status else type(exc).__name__)
