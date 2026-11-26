"""Remediation in incident records (audit rule G17): verification, recovery and undo, derived only from the action catalog."""

from pathlib import Path

import pytest

from rca.core.spec import get_spec
from rca.corpus import remediation
from rca.corpus.audit import audit_record
from rca.corpus.check import parse

SPEC = get_spec()
RECORDS = sorted(Path("corpus/records/scripted").glob("inc-*.md"))
TIMED_ACTIONS = {"ranker_config_rollback", "service_deploy_rollback"}  # the only catalog actions that name a recovery time


def _g17(meta: dict, body: str) -> list[str]:
    return [f.message for f in audit_record(meta, body, SPEC) if f.rule == "G17"]


def _record(kind: str, cause: str | None = None) -> tuple[dict, str]:
    for path in RECORDS:
        meta, body = parse(path)
        if meta["kind"] == kind and (cause is None or meta["causes"] == [cause]):
            return meta, body
    raise AssertionError(f"no {kind} record for {cause}")


def test_recovery_time_comes_from_the_catalog_and_the_bucket_length():
    bucket = SPEC.shop.time.bucket_minutes
    for cause, body in SPEC.causes.cause.items():
        plan = remediation.for_cause(SPEC, cause)
        if not body.action:
            assert plan is None
        elif body.action in TIMED_ACTIONS:
            assert plan.recovery_minutes == 2 * bucket and "two buckets" in SPEC.actions.action[body.action].expected_effect
        else:
            assert plan.recovery_minutes is None and "bucket" not in SPEC.actions.action[body.action].expected_effect


def test_every_record_passes_the_remediation_rule():
    assert len(RECORDS) == 450
    failures = {path.stem: _g17(*parse(path)) for path in RECORDS}
    assert {name: found for name, found in failures.items() if found} == {}


def test_records_state_a_recovery_time_only_for_cataloged_actions():
    for path in RECORDS:
        meta, body = parse(path)
        resolution = body.split("## Resolution")[1]
        timed_here = any(action in resolution for action in TIMED_ACTIONS)
        assert (remediation.RECOVERY_CLAIM in resolution) == timed_here, path.stem
        assert "recovery:" in resolution.lower() and "re-test" in resolution.lower() or meta["causes"] == ["traffic_mix"]


def test_resolution_has_no_numerals_and_no_live_parameter_values():
    """Numbers are spelled out (check.py counts digits as metrics) and parameters such as a ranker version never appear."""
    import re

    for path in RECORDS:
        resolution = parse(path)[1].split("## Resolution")[1]
        assert not re.search(r"\d|\bv\d", resolution.lower()), path.stem  # the generic word 'version' (spec wording) is fine; v41 is not


def test_single_cause_records_carry_the_catalog_undo_and_risk():
    meta, body = _record("single", "payment_failure")
    row = SPEC.actions.action["payment_route_switch"]
    resolution = body.split("## Resolution")[1].lower()
    assert f"undo: {row.undo.lower()}" in resolution and f"risk: {row.risk.lower()}" in resolution


def test_transient_and_inconclusive_records_say_no_recovery_time_applies():
    for kind in ("transient", "inconclusive"):
        meta, body = _record(kind)
        resolution = body.split("## Resolution")[1].lower()
        assert "recovery:" in resolution and remediation.RECOVERY_CLAIM not in resolution


@pytest.mark.parametrize(
    ("kind", "cause", "mutate", "expected"),
    [
        ("single", "payment_failure", lambda r: r.replace("Recovery:", "Recovery: expected within about ten minutes;", 1), "catalog gives none"),
        ("single", "payment_failure", lambda r: r.replace("Recovery:", "Notes:"), "no recovery statement"),
        ("single", "payment_failure", lambda r: r.replace("re-test", "look at"), "re-test"),
        ("single", "ranking", lambda r: r.replace("within about", "eventually"), "omits"),
        ("single", "payment_failure", lambda r: r.replace("Undo:", "Revert:"), "Undo"),
        ("transient", None, lambda r: r + " It recovered within about ten minutes.", "catalog gives none"),
    ],
)
def test_the_audit_catches_invented_or_missing_remediation(kind, cause, mutate, expected):
    meta, body = _record(kind, cause)
    head, resolution = body.split("## Resolution")
    broken = head + "## Resolution" + mutate(resolution)
    assert broken != body
    assert any(expected in message for message in _g17(meta, broken)), _g17(meta, broken)
