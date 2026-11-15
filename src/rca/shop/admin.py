"""The admin API (/admin/...): what the remediation executor (step 9) calls, and only that (plan step 2).

Every route:
- needs an `Idempotency-Key` header: a repeated key returns the stored answer and changes nothing;
- needs `expected_current` (except the inventory re-sync, which is safe to repeat): if the shop's current value
  differs, the answer is 409 with both values, which is the shop's own guard against acting on an outdated plan;
- needs the approver's name, and writes a change-log row authored `remediation:<name>`;
- answers `{status, change_id}`.

Only successful answers are stored under the key, so a plan that was refused as outdated can be retried with the same key once the
state matches. A key repeated with a different request is refused (422), never answered with the wrong stored answer.
Each undo (`/reapply`) applies the value that was just replaced, so it is the same operation with another target.
"""

import hashlib
from collections.abc import Callable
from datetime import datetime

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, field_validator, model_validator

from rca.core.constants import CATEGORIES, LIMITS
from rca.shop.world import World, WorldError
from rca.telemetry.changelog import stamp

router = APIRouter(prefix="/admin")


# ---------------------------------------------------------------------------------------------------------------- requests
class Approved(BaseModel):
    approver: str

    @field_validator("approver")
    @classmethod
    def _name_length(cls, name: str) -> str:
        name = name.strip()
        if not LIMITS.approver_name_min <= len(name) <= LIMITS.approver_name_max:
            raise ValueError(f"the approver's name must have {LIMITS.approver_name_min} to {LIMITS.approver_name_max} characters")
        return name


class Guarded(Approved):
    expected_current: str | None = None


def known_categories(categories: list[str] | None) -> list[str] | None:
    if categories is not None and (unknown := set(categories) - set(CATEGORIES)):
        raise ValueError(f"unknown categories {sorted(unknown)}")
    return categories


class RankerTarget(Guarded):
    to_version: str
    categories: list[str] | None = None  # all categories if not given

    _check_categories = field_validator("categories")(known_categories)


class DeployTarget(Guarded):
    service: str
    to_version: str


class PricesTarget(Guarded):
    price_list_id: str | None = None
    promotion_schedule_id: str | None = None
    promo_code: str | None = None  # an expired promo code is restored by giving it its end date back (null: no end date)
    promo_code_end: datetime | None = None

    @model_validator(mode="after")
    def _exactly_one(self):
        if sum(x is not None for x in (self.price_list_id, self.promotion_schedule_id, self.promo_code)) != 1:
            raise ValueError("give exactly one of price_list_id, promotion_schedule_id and promo_code")
        return self


class DeliveryTarget(Guarded):
    to_version: str


class PaymentTarget(Guarded):
    route: str


class Resync(Approved):
    categories: list[str]

    _check_categories = field_validator("categories")(known_categories)


class ResyncUndo(Approved):
    change_id: str


# ------------------------------------------------------------------------------------------------------------------- the guard
def _world(request: Request) -> World:
    world = getattr(request.app.state, "world", None)
    if world is None:
        raise HTTPException(503, {"error": "the shop is not running: there is no catalog (run `rca build-catalog`)"})
    return world


def guarded(
    request: Request, key: str | None, body: BaseModel, current: Callable[[], object] | None, act: Callable[[str], str | None]
):
    """Check the idempotency key and `expected_current`, carry the change out, store the answer. All under the world's lock."""
    if not key:
        raise HTTPException(400, {"error": "the Idempotency-Key header is required"})
    world = _world(request)
    request_hash = hashlib.sha256(f"{request.url.path}\n{body.model_dump_json()}".encode()).hexdigest()
    with world.lock:
        stored = world.idempotency_get(key)
        if stored:
            stored_hash, status_code, answer = stored
            if stored_hash != request_hash:
                raise HTTPException(422, {"error": "this Idempotency-Key was used for a different request"})
            return JSONResponse(answer, status_code=status_code)
        if current is not None:
            now = current()
            expected = getattr(body, "expected_current", None)
            if expected != now:
                raise HTTPException(
                    409, {"error": "the shop has changed since the plan was made", "expected": expected, "current": now}
                )
        try:
            change_id = act(f"remediation:{body.approver}")  # type: ignore[attr-defined]
        except WorldError as error:
            raise HTTPException(422, {"error": str(error)}) from None
        answer = {"status": "applied", "change_id": change_id}
        world.idempotency_put(key, request_hash, 200, answer)
    return answer


# ------------------------------------------------------------------------------------------------------------------- the routes
def _ranker(request: Request, key: str | None, body: RankerTarget, verb: str):
    world = _world(request)
    note = f"Ranker config {verb} to {body.to_version} (approved by {body.approver})"
    return guarded(
        request,
        key,
        body,
        lambda: world.ranker_version_of(body.categories),
        lambda author: world.ranker_activate(body.to_version, body.categories, author, note),
    )


def _deploy(request: Request, key: str | None, body: DeployTarget, verb: str):
    world = _world(request)
    note = f"{body.service} {verb} to {body.to_version} (approved by {body.approver})"
    return guarded(
        request,
        key,
        body,
        lambda: world.service_version(body.service) if body.service in world.services else None,
        lambda author: world.service_activate(body.service, body.to_version, author, note),
    )


def _prices(request: Request, key: str | None, body: PricesTarget, verb: str):
    world = _world(request)
    if body.promo_code:
        code, end = body.promo_code, body.promo_code_end
        note = f"Promo code {code} {verb}: end date {stamp(end) if end else 'removed'} (approved by {body.approver})"
        return guarded(
            request,
            key,
            body,
            lambda: world.promo_code(code)["end"],
            lambda author: world.promo_code_set_end(code, end, author, note),
        )
    target = body.price_list_id or body.promotion_schedule_id
    note = f"Prices {verb} to {target} (approved by {body.approver})"

    def current():
        return world.price_list_id if body.price_list_id else world.schedule_id

    return guarded(
        request,
        key,
        body,
        current,
        lambda author: world.price_restore(body.price_list_id, body.promotion_schedule_id, author, note),
    )


def _delivery(request: Request, key: str | None, body: DeliveryTarget, verb: str):
    world = _world(request)
    note = f"Delivery policy {verb} to {body.to_version} (approved by {body.approver})"
    return guarded(
        request, key, body, lambda: world.delivery_id, lambda author: world.delivery_activate(body.to_version, author, note)
    )


def _payment(request: Request, key: str | None, body: PaymentTarget, verb: str):
    world = _world(request)
    note = f"Payment traffic {verb}: {body.route} route (approved by {body.approver})"
    return guarded(request, key, body, lambda: world.active_route, lambda author: world.payment_switch(body.route, author, note))


@router.post("/ranker/rollback")
def ranker_rollback(request: Request, body: RankerTarget, idempotency_key: str | None = Header(default=None)):
    return _ranker(request, idempotency_key, body, "rolled back")


@router.post("/ranker/reapply")
def ranker_reapply(request: Request, body: RankerTarget, idempotency_key: str | None = Header(default=None)):
    return _ranker(request, idempotency_key, body, "re-applied")


@router.post("/deploy/rollback")
def deploy_rollback(request: Request, body: DeployTarget, idempotency_key: str | None = Header(default=None)):
    return _deploy(request, idempotency_key, body, "rolled back")


@router.post("/deploy/reapply")
def deploy_reapply(request: Request, body: DeployTarget, idempotency_key: str | None = Header(default=None)):
    return _deploy(request, idempotency_key, body, "re-applied")


@router.post("/prices/restore")
def prices_restore(request: Request, body: PricesTarget, idempotency_key: str | None = Header(default=None)):
    return _prices(request, idempotency_key, body, "restored")


@router.post("/prices/reapply")
def prices_reapply(request: Request, body: PricesTarget, idempotency_key: str | None = Header(default=None)):
    return _prices(request, idempotency_key, body, "re-applied")


@router.post("/delivery/restore")
def delivery_restore(request: Request, body: DeliveryTarget, idempotency_key: str | None = Header(default=None)):
    return _delivery(request, idempotency_key, body, "restored")


@router.post("/delivery/reapply")
def delivery_reapply(request: Request, body: DeliveryTarget, idempotency_key: str | None = Header(default=None)):
    return _delivery(request, idempotency_key, body, "re-applied")


@router.post("/payment/route")
def payment_route(request: Request, body: PaymentTarget, idempotency_key: str | None = Header(default=None)):
    return _payment(request, idempotency_key, body, "switched")


@router.post("/payment/reapply")
def payment_reapply(request: Request, body: PaymentTarget, idempotency_key: str | None = Header(default=None)):
    return _payment(request, idempotency_key, body, "re-applied")


@router.post("/inventory/resync")
def inventory_resync(request: Request, body: Resync, idempotency_key: str | None = Header(default=None)):
    world = _world(request)
    note = f"Inventory feed re-synced for {', '.join(body.categories)} (approved by {body.approver})"
    return guarded(request, idempotency_key, body, None, lambda author: world.feed_resync(body.categories, author, note))


@router.post("/inventory/reapply")
def inventory_reapply(request: Request, body: ResyncUndo, idempotency_key: str | None = Header(default=None)):
    world = _world(request)
    note = f"Inventory re-sync {body.change_id} undone (approved by {body.approver})"
    return guarded(request, idempotency_key, body, None, lambda author: world.feed_reapply(body.change_id, author, note))
