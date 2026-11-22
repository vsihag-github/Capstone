"""JSON validation and repair for model output.

Order: strict parse, then a bounded set of mechanical repairs (code fences, text around the object, trailing commas, smart
quotes, a missing closing brace), then schema validation. At most one repair pass; a failure says why so the caller can make
its single allowed re-ask. The repair never invents content: it only removes or closes.
"""

import json
import re
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError

_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)
_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)


@dataclass(frozen=True)
class Parsed:
    ok: bool
    value: Any = None
    repaired: bool = False
    error: str = ""
    steps: tuple[str, ...] = ()


def _balanced_object(text: str) -> str | None:
    start = next((i for i, c in enumerate(text) if c in "{["), None)
    if start is None:
        return None
    depth, in_string, escape = 0, False, False
    for i in range(start, len(text)):
        c = text[i]
        if in_string:
            escape = (c == "\\") and not escape
            if c == '"' and not escape:
                in_string = False
            continue
        if c == '"':
            in_string = True
        elif c in "{[":
            depth += 1
        elif c in "}]":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    return text[start:] + _closers(text[start:])  # truncated: close what is open


def _closers(fragment: str) -> str:
    stack, in_string, escape = [], False, False
    for c in fragment:
        if in_string:
            escape = (c == "\\") and not escape
            if c == '"' and not escape:
                in_string = False
            continue
        if c == '"':
            in_string = True
        elif c in "{[":
            stack.append("}" if c == "{" else "]")
        elif c in "}]" and stack:
            stack.pop()
    return ('"' if in_string else "") + "".join(reversed(stack))


def parse(text: str) -> Parsed:
    try:
        return Parsed(True, json.loads(text))
    except ValueError:
        pass
    steps: list[str] = []
    work = _THINK.sub("", text)
    if (fenced := _FENCE.search(work)) is not None:
        work, steps = fenced.group(1), [*steps, "fence"]
    smart = work.translate({0x201C: '"', 0x201D: '"', 0x2018: "'", 0x2019: "'"})
    if smart != work:
        work, steps = smart, [*steps, "smart_quotes"]
    isolated = _balanced_object(work)
    if isolated is None:
        return Parsed(False, error="no JSON object found")
    if isolated != work.strip():
        work, steps = isolated, [*steps, "isolate"]
    no_commas = re.sub(r",\s*([}\]])", r"\1", work)
    if no_commas != work:
        work, steps = no_commas, [*steps, "trailing_comma"]
    try:
        return Parsed(True, json.loads(work), True, steps=tuple(steps))
    except ValueError as error:
        return Parsed(False, error=f"not valid JSON after repair: {error}", steps=tuple(steps))


def validate[T: BaseModel](text: str, model: type[T]) -> tuple[T | None, Parsed, str]:
    """Parse (with repair) then validate against a pydantic model. Returns (object or None, parse result, error text)."""
    parsed = parse(text)
    if not parsed.ok:
        return None, parsed, parsed.error
    try:
        return model.model_validate(parsed.value), parsed, ""
    except ValidationError as error:
        first = error.errors()[0]
        return None, parsed, f"{'.'.join(str(p) for p in first['loc'])}: {first['msg']}"
