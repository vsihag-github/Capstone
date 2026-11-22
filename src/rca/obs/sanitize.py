"""What may leave the process in a trace: never a key, never personal data.

Traces carry sizes, counts, hashes, statuses and the names of controlled arguments; free text (a prompt, a reply, a search
query, a ticket) is not sent unless content capture is switched on, and then only after `scrub`. `scrub` is a net, not a
proof: it removes the configured secrets by value, key-shaped strings, e-mail addresses, phone-like and card-like numbers.
"""

import hashlib
import os
import re
from typing import Any

SECRET_ENV = ("LANGFUSE_SECRET_KEY", "LANGFUSE_PUBLIC_KEY", "LLM_API_KEY", "EMBEDDINGS_API_KEY")
_PATTERNS = (
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{8,}"), "[secret]"),
    (re.compile(r"\b(?:sk|pk|lf|ghp|gho|xox[bap])[-_][A-Za-z0-9_-]{8,}"), "[secret]"),
    (re.compile(r"\b[A-Za-z0-9+/_=-]{32,}\b"), "[secret]"),
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[email]"),
    (re.compile(r"(?<!\w)[+(]?\d[\d ().-]{7,}\d(?!\w)"), "[number]"),  # phone numbers, card numbers, long ids
)
_ISO = re.compile(r"\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?)?")  # a timestamp is not a phone number
# The arguments of a tool that are controlled vocabulary or times (safe to show); anything else is reduced to a length and a hash.
SAFE_ARGS = frozenset(
    ("slice", "dimension", "stage", "kind", "category", "document_type", "cause", "start", "end")
    + ("top_n", "to_version", "from_version", "types", "kinds")
)


def short_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def scrub(text: Any, limit: int = 200) -> str:
    out = str(text)
    for name in SECRET_ENV:
        value = os.environ.get(name, "").strip()
        if len(value) >= 4:
            out = out.replace(value, "[secret]")
    stamps: list[str] = []
    out = _ISO.sub(lambda m: stamps.append(m[0]) or f"\x00{len(stamps) - 1}\x00", out)
    for pattern, replacement in _PATTERNS:
        out = pattern.sub(replacement, out)
    out = re.sub(r"\x00(\d+)\x00", lambda m: stamps[int(m[1])], out)
    out = " ".join(out.split())
    return out if len(out) <= limit else out[: limit - 1] + "…"


def scalar(value: Any, limit: int = 80) -> Any:
    """A value made safe to attach: numbers and booleans as they are, text scrubbed and cut, containers by size."""
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return scrub(value, limit)
    if isinstance(value, (list, tuple, set)):
        return f"<{len(value)} items>"
    if isinstance(value, dict):
        return f"<{len(value)} fields>"
    return scrub(value, limit)


def args_summary(args: dict[str, Any]) -> dict[str, Any]:
    """Tool arguments for a span: controlled ones by value, free text (a query, a typed id) by length and hash."""
    out: dict[str, Any] = {}
    for name, value in sorted(args.items()):
        if name in SAFE_ARGS and not isinstance(value, (dict, set)):
            out[name] = [scalar(v) for v in value] if isinstance(value, (list, tuple)) else scalar(value)
        elif isinstance(value, str):
            out[name] = f"<{len(value)} chars sha256:{short_hash(value)}>"
        else:
            out[name] = scalar(value)
    return out


FREE_TEXT_KEYS = frozenset(("reason", "message", "text", "note", "quote", "query", "error", "detail"))


def event_summary(payload: dict[str, Any]) -> dict[str, Any]:
    """An event payload for a span: ids, statuses and counts as they are; a free-text field by length and hash."""
    out: dict[str, Any] = {}
    for key, value in sorted(payload.items()):
        if isinstance(value, str) and str(key) in FREE_TEXT_KEYS:
            out[str(key)] = f"<{len(value)} chars sha256:{short_hash(value)}>"
        else:
            out[str(key)] = scalar(value)
    return out
