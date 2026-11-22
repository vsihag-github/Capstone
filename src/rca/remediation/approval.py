"""Human in the loop: typed approval, hash checked twice, append-only audit, execution on the demo shop, undo.

Lifecycle (every transition is one audit row, tied to the plan hash):
    proposed -> approved -> executed -> undone        (refusals are rows too: approval_refused, execute_refused, undo_refused)

* Approval is typed: the approver names themselves and types `APPROVE <first 8 hex of the plan hash>`. Typing the hash binds the
  approval to this exact plan, so a click on an old screen cannot approve a newer plan.
* The hash is recomputed from the plan's content at approval **and again at execution**. A plan edited in between (tampered)
  no longer matches and is refused. The live fingerprint (published shop state) is compared at both points too: a stale plan
  is refused.
* The shop checks `expected_current` itself as a third guard. A step the shop refuses stops the run; steps already applied stay
  recorded so they can be undone.
* Only the demo shop: the target's host must be on an allow-list (loopback and the compose service name by default).
* Nothing is verified recovery: an executed plan only means the shop accepted the change.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import urlparse

import httpx

from rca.core.constants import LIMITS
from rca.remediation import shop_actions
from rca.remediation.audit import AuditLog
from rca.remediation.plan import Proposal, Step, plan_id, recompute_hash

DEMO_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "shop"})


class Refused(Exception):
    """A guard stopped the action. The message is safe to show; the refusal is also in the audit log."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def approval_phrase(plan: Proposal) -> str:
    return f"APPROVE {plan.hash[:8]}"


def undo_phrase(plan: Proposal) -> str:
    return f"UNDO {plan.hash[:8]}"


@dataclass
class ShopTarget:
    """The demo shop's admin API. `http` is any httpx client (a TestClient in tests)."""

    base_url: str
    http: httpx.Client | None = None
    allowed_hosts: frozenset[str] = DEMO_HOSTS
    timeout: float = 10.0
    _client: httpx.Client = field(init=False, repr=False)

    def __post_init__(self):
        host = urlparse(self.base_url).hostname or ""
        if host not in self.allowed_hosts:
            raise Refused(
                "not_demo_shop", f"{host or 'that address'} is not the demo shop; remediation runs on the demo shop only"
            )
        self._client = self.http or httpx.Client(timeout=self.timeout)

    def post(self, path: str, body: dict, key: str) -> tuple[int, dict]:
        try:
            response = self._client.post(self.base_url.rstrip("/") + path, json=body, headers={"Idempotency-Key": key})
        except httpx.HTTPError:
            return 0, {"error": "the shop did not answer"}
        try:
            data = response.json()
        except ValueError:
            data = {}
        return response.status_code, data.get("detail", data) if response.status_code >= 400 else data


class Remediator:
    def __init__(self, audit: AuditLog, shop: ShopTarget, live_fingerprint: Callable[[], dict[str, str]]):
        self.audit, self.shop, self.live_fingerprint = audit, shop, live_fingerprint

    # ---- bookkeeping ---------------------------------------------------------------------------------------------------------
    def _log(self, plan: Proposal, actor: str, event: str, **details) -> None:
        self.audit.append(plan_id(plan), plan.hash, actor, event, details)

    def _refuse(self, plan: Proposal, actor: str, event: str, code: str, message: str) -> Refused:
        self._log(plan, actor or "unknown", event, code=code, message=message)
        return Refused(code, message)

    def status(self, plan: Proposal) -> str:
        """proposed | approved | executed | undone | partial (a step was refused mid-run) from the audit log alone."""
        last = self.audit.latest(plan_id(plan), "proposed", "approved", "executed", "undone", "partially_executed")
        return {"partially_executed": "partial"}.get(last["event"], last["event"]) if last else "unknown"

    def _check_plan(self, plan: Proposal, actor: str, event: str) -> None:
        if recompute_hash(plan) != plan.hash:
            raise self._refuse(
                plan, actor, event, "tampered", "The plan was changed after it was proposed; its hash no longer matches."
            )
        live = self.live_fingerprint()
        if live != plan.fingerprint:
            raise self._refuse(
                plan, actor, event, "stale", "The shop has changed since this plan was made. Ask for a new investigation."
            )

    @staticmethod
    def _name(approver: str) -> str:
        name = approver.strip()
        if not LIMITS.approver_name_min <= len(name) <= LIMITS.approver_name_max:
            raise Refused(
                "approver", f"the approver's name needs {LIMITS.approver_name_min} to {LIMITS.approver_name_max} characters"
            )
        return name

    # ---- the lifecycle ---------------------------------------------------------------------------------------------------------
    def record_proposal(self, plan: Proposal, actor: str = "investigator") -> None:
        content = {
            "steps": [step.__dict__ for step in plan.steps],
            "fingerprint": plan.fingerprint,
            "incident_id": plan.incident_id,
            "version": plan.version,
        }
        for step in plan.steps:
            shop_actions.check(step)  # a plan the executor could not run is never offered for approval
        self._log(plan, actor, "proposed", content=content)

    def approve(self, plan: Proposal, approver: str, typed: str) -> None:
        name = self._name(approver)
        if self.status(plan) != "proposed":
            raise self._refuse(
                plan, name, "approval_refused", "state", f"This plan is {self.status(plan)}, not waiting for approval."
            )
        self._check_plan(plan, name, "approval_refused")
        if typed.strip() != approval_phrase(plan):
            raise self._refuse(plan, name, "approval_refused", "phrase", f"Type exactly: {approval_phrase(plan)}")
        self._log(plan, name, "approved", approver=name, steps=len(plan.steps))

    def execute(self, plan: Proposal) -> list[dict]:
        approved = self.audit.latest(plan_id(plan), "approved")
        if self.status(plan) != "approved" or approved is None:
            raise self._refuse(plan, "executor", "execute_refused", "not_approved", "There is no current approval for this plan.")
        if approved["plan_hash"] != plan.hash:
            raise self._refuse(plan, "executor", "execute_refused", "hash_changed", "The approval was for a different plan.")
        approver = approved["actor"]
        self._check_plan(plan, approver, "execute_refused")  # second hash check, second freshness check
        results: list[dict] = []
        for step in plan.steps:
            path, body = shop_actions.forward(step)
            code, answer = self.shop.post(path, {**body, "approver": approver}, f"{plan.hash[:16]}:{step.n}:do")
            if code != 200:
                self._log(plan, approver, "partially_executed", applied=results, failed_step=step.n, status=code, answer=answer)
                raise Refused(
                    "shop_refused", f"The shop refused step {step.n} ({code}); {len(results)} earlier step(s) were applied."
                )
            results.append({"step": step.n, "action": step.action, "change_id": answer.get("change_id")})
        self._log(plan, approver, "executed", applied=results)
        return results

    def undo(self, plan: Proposal, approver: str, typed: str) -> list[dict]:
        name = self._name(approver)
        done = self.audit.latest(plan_id(plan), "executed", "partially_executed")
        if self.status(plan) not in ("executed", "partial") or done is None:
            raise self._refuse(plan, name, "undo_refused", "state", "Nothing has been applied, or it was already undone.")
        if recompute_hash(plan) != plan.hash or done["plan_hash"] != plan.hash:
            raise self._refuse(plan, name, "undo_refused", "tampered", "The plan does not match what was executed.")
        if typed.strip() != undo_phrase(plan):
            raise self._refuse(plan, name, "undo_refused", "phrase", f"Type exactly: {undo_phrase(plan)}")
        applied = {item["step"]: item for item in json.loads(done["details"])["applied"]}
        results: list[dict] = []
        for step in reversed(plan.steps):
            if step.n not in applied:
                continue
            path, body = shop_actions.undo(step, applied[step.n].get("change_id"))
            code, answer = self.shop.post(path, {**body, "approver": name}, f"{plan.hash[:16]}:{step.n}:undo")
            if code != 200:
                self._log(plan, name, "undo_failed", undone=results, failed_step=step.n, status=code, answer=answer)
                raise Refused(
                    "shop_refused", f"The shop refused to undo step {step.n} ({code}); {len(results)} step(s) were undone."
                )
            results.append({"step": step.n, "change_id": answer.get("change_id")})
        self._log(plan, name, "undone", undone=results)
        return results


def load_plan(audit: AuditLog, plan_id_: str) -> Proposal | None:
    """Rebuild a recorded proposal from the audit log (what a screen shows after a reload). The hash is stored, not trusted:
    callers re-verify with `recompute_hash` at approval and execution."""
    row = next((r for r in audit.entries(plan_id_) if r["event"] == "proposed"), None)
    if row is None:
        return None
    content = json.loads(row["details"])["content"]
    steps = tuple(Step(**{**s, "rationale": tuple(s["rationale"])}) for s in content["steps"])
    return Proposal(content["incident_id"], content["version"], steps, content["fingerprint"], row["plan_hash"])
