"""Secret handling: nothing secret reaches a log, a trace, a report or a screen.

`redact` masks known key shapes and any value named in the environment variables that hold keys. `RedactingFilter` applies it to
every log record. Keys are never read from `.env` here; only the process environment is consulted.
"""

import logging
import os
import re

_SHAPES = (
    re.compile(r"\bsk-[A-Za-z0-9_-]{8,}"),
    re.compile(r"\b(pk|sk)-lf-[A-Za-z0-9-]{8,}"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{8,}"),
    re.compile(r"(?i)\b(api[_-]?key|secret|token|password|authorization)(\s*[:=]\s*)[^\s,;'\"}]{4,}"),
    re.compile(r"\b[A-Fa-f0-9]{40,}\b"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
)
SECRET_ENV_HINTS = ("KEY", "TOKEN", "SECRET", "PASSWORD")
MASK = "[secret]"


def known_values(environ: dict[str, str] | None = None) -> tuple[str, ...]:
    env = os.environ if environ is None else environ
    values = [v for k, v in env.items() if any(h in k.upper() for h in SECRET_ENV_HINTS) and len(v) >= 8]
    return tuple(sorted(set(values), key=len, reverse=True))


def redact(text: str, environ: dict[str, str] | None = None) -> str:
    for value in known_values(environ):
        text = text.replace(value, MASK)
    for shape in _SHAPES:
        keep = shape.groups >= 2  # "name=value" shapes keep the name
        text = shape.sub(lambda m, keep=keep: f"{m.group(1)}{m.group(2)}{MASK}" if keep else MASK, text)
    return text


def contains_secret(text: str, environ: dict[str, str] | None = None) -> bool:
    return redact(text, environ) != text


def redact_mapping(data, environ: dict[str, str] | None = None):
    """Redact every string in nested dicts and lists (span attributes, trace payloads). Keys that look secret are masked whole."""
    if isinstance(data, str):
        return redact(data, environ)
    if isinstance(data, dict):
        return {
            k: (MASK if any(h in str(k).upper() for h in SECRET_ENV_HINTS) and isinstance(v, str) else redact_mapping(v, environ))
            for k, v in data.items()
        }
    if isinstance(data, list | tuple):
        return [redact_mapping(v, environ) for v in data]
    return data


class RedactingFilter(logging.Filter):
    """Attach to a logger or handler: masks secrets in the message and its arguments before anything is written."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage())
        record.args = None
        return True
