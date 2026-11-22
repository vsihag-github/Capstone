"""Immutable catalog-only remediation proposal; no report, no proposal.

This module deliberately cannot execute actions. Step 8 must supply a verified report and
fresh published-state checks before a plan may be proposed or approved.
"""

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from rca.core.spec import Spec


@dataclass(frozen=True)
class Step:
    n: int
    cause: str
    action: str
    target: str
    params: dict[str, Any]
    rationale: tuple[str, ...]
    expected_effect: str
    risk: str
    undo: str


@dataclass(frozen=True)
class Proposal:
    incident_id: str
    version: int
    steps: tuple[Step, ...]
    fingerprint: dict[str, str]
    hash: str


def canonical(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(payload: dict) -> str:
    return hashlib.sha256(canonical(payload).encode("utf-8")).hexdigest()


def content_of(plan: "Proposal") -> dict:
    """The exact payload the hash covers. The approver and the executor both recompute from this, never from `plan.hash`."""
    return {
        "incident_id": plan.incident_id,
        "version": plan.version,
        "steps": [step.__dict__ for step in plan.steps],
        "fingerprint": plan.fingerprint,
    }


def recompute_hash(plan: "Proposal") -> str:
    return digest(content_of(plan))


def plan_id(plan: "Proposal") -> str:
    return f"{plan.incident_id}:v{plan.version}"


def propose(
    report: dict,
    spec: Spec,
    *,
    fingerprint: dict[str, str],
    verified_active: dict[str, bool],
    targets: dict[str, dict],
    version: int = 1,
) -> Proposal | None:
    """Build only when the verified report authorizes an active catalog cause.

    Targets and their expected_current values must come from current published state,
    not model output or historical documents. This function does not validate freshness;
    a future executor must re-check it at approval and again at the shop.
    """
    if version < 1:
        raise ValueError("plan version must be positive")
    if report.get("incomplete") or report.get("retest", {}).get("status") != "confirmed":
        return None
    if report.get("outcome") in {None, "inconclusive", "no_confirmed_drop", "traffic_mix"}:
        return None
    incident_id = str(report["incident_id"])
    choices = report.get("causes", [])
    if not isinstance(choices, list) or not choices:
        return None
    steps = []
    for item in choices:
        cause_id = item["cause"]
        if item.get("level") not in {"High", "Medium"} or cause_id == "traffic_mix":
            continue
        cause = spec.causes.cause.get(cause_id)
        if cause is None or not cause.action or not verified_active.get(cause_id, False):
            continue
        details = targets.get(cause_id)
        if not details or not details.get("target") or not details.get("params"):
            continue
        params = details["params"]
        if not isinstance(params, dict) or (cause_id != "inventory" and not params.get("expected_current")):
            continue
        action = spec.actions.action[cause.action]
        claims = tuple(item.get("claim_ids", []))
        if not claims or not all(isinstance(claim, str) and claim in report.get("claims", {}) for claim in claims):
            continue
        steps.append(
            Step(
                len(steps) + 1,
                cause_id,
                cause.action,
                details["target"],
                params.copy(),
                claims,
                action.expected_effect,
                action.risk,
                action.undo,
            )
        )
    if not steps:
        return None
    plan = Proposal(incident_id, version, tuple(steps), fingerprint.copy(), "")
    return Proposal(incident_id, version, plan.steps, plan.fingerprint, recompute_hash(plan))
