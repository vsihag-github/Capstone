"""Tool whitelist and the no-raw-SQL rule.

The agent may call only registered tools, with arguments their schemas accept. No argument may reach a database as SQL: tools
take typed values and build their own parameterised queries. `check_call` is the gate every tool request passes before
`call_tool` runs; model text is never executed or interpolated into a statement.
"""

import re
from dataclasses import dataclass
from typing import Any

_SQL = re.compile(
    r"(?i)\b(select\b[^;]{0,200}\bfrom|insert\s+into|update\b[^;]{0,60}\bset|delete\s+from|drop\s+(table|database|index)|alter\s+table"
    r"|create\s+(table|trigger|index)|attach\s+database|pragma\s+\w+|union\s+select|exec(ute)?\s*\()|;\s*--|/\*.*?\*/|\bor\s+1\s*=\s*1\b"
)
FORBIDDEN_PARAM_NAMES = ("sql", "query_sql", "statement", "raw", "where", "expression")


@dataclass(frozen=True)
class CallCheck:
    allowed: bool
    reason: str = ""


def looks_like_sql(value: Any) -> bool:
    if isinstance(value, str):
        return bool(_SQL.search(value))
    if isinstance(value, dict):
        return any(looks_like_sql(k) or looks_like_sql(v) for k, v in value.items())
    if isinstance(value, list | tuple | set):
        return any(looks_like_sql(v) for v in value)
    return False


def check_call(name: str, args: dict[str, Any], allowed_tools: set[str] | frozenset[str]) -> CallCheck:
    if name not in allowed_tools:
        return CallCheck(False, f"tool {name!r} is not on the whitelist")
    if not isinstance(args, dict):
        return CallCheck(False, "arguments must be an object")
    for key in args:
        if str(key).lower() in FORBIDDEN_PARAM_NAMES:
            return CallCheck(False, f"argument {key!r} is not allowed: tools take typed values, never SQL")
    if looks_like_sql(args):
        return CallCheck(False, "an argument looks like SQL; tools never run model-written statements")
    return CallCheck(True)


def registered_tools() -> frozenset[str]:
    from rca.tools import REGISTRY

    return frozenset(REGISTRY)
