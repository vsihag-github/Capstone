"""JSON-lines logs under data/logs/, with the API key and any bearer token replaced by [redacted] (plan step 0).

This is the base of edge case EC-G3: a secret must never reach a log, however it got into the message.
"""

import json
import logging
import re
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REDACTED = "[redacted]"
_BEARER = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=\-]+", re.IGNORECASE)
_STANDARD_ATTRIBUTES = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__) | {"message", "asctime", "taskName"}
_HANDLER_TAG = "_rca_handler"


def redact(text: str, secrets: Iterable[str] = ()) -> str:
    """Replace each secret, and any `Bearer <token>`, with [redacted]."""
    for secret in secrets:
        if secret:
            text = text.replace(secret, REDACTED)
    return _BEARER.sub(REDACTED, text)


def _redact_value(value: Any, secrets: list[str]) -> Any:
    if isinstance(value, str):
        return redact(value, secrets)
    if isinstance(value, dict):
        return {str(k): _redact_value(v, secrets) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_redact_value(v, secrets) for v in value]
    return value if isinstance(value, (int, float, bool)) or value is None else redact(str(value), secrets)


class RedactingFilter(logging.Filter):
    """Rewrites the message before any handler sees it. `secrets` is a function so a key set later is still caught."""

    def __init__(self, secrets: Callable[[], Iterable[str]]) -> None:
        super().__init__()
        self._secrets = secrets

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage(), list(self._secrets()))
        record.args = ()
        return True


class JsonLinesFormatter(logging.Formatter):
    def __init__(self, program: str, secrets: Callable[[], Iterable[str]]) -> None:
        super().__init__()
        self._program = program
        self._secrets = secrets

    def format(self, record: logging.LogRecord) -> str:
        secrets = list(self._secrets())
        entry: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "program": self._program,
            "logger": record.name,
            "message": redact(record.getMessage(), secrets),
        }
        if record.exc_info:
            entry["exception"] = redact(self.formatException(record.exc_info), secrets)
        for key, value in record.__dict__.items():
            if key not in _STANDARD_ATTRIBUTES and not key.startswith("_"):
                entry[key] = _redact_value(value, secrets)
        return json.dumps(entry, ensure_ascii=False, default=str)


def setup_logging(
    log_dir: Path,
    program: str,
    secrets: Callable[[], Iterable[str]] = lambda: (),
    level: int = logging.INFO,
    to_console: bool = True,
) -> logging.Logger:
    """Configure the `rca` logger: one JSON-lines file per program, plus the console. Safe to call again."""
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("rca")
    for old in [h for h in logger.handlers if getattr(h, _HANDLER_TAG, False)]:
        logger.removeHandler(old)
        old.close()
    handlers: list[logging.Handler] = [logging.FileHandler(log_dir / f"{program}.jsonl", encoding="utf-8")]
    if to_console:
        handlers.append(logging.StreamHandler())
    for handler in handlers:
        handler.setFormatter(JsonLinesFormatter(program, secrets))
        handler.addFilter(RedactingFilter(secrets))
        setattr(handler, _HANDLER_TAG, True)
        logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = False
    return logger
