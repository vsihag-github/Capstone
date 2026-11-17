"""No verified report, no plan; never accept model-invented actions."""

import sqlite3
from datetime import UTC, datetime

import pytest

from rca.core.clock import FakeClock
from rca.core.spec import get_spec
from rca.remediation.audit import AuditLog
from rca.remediation.plan import propose


def report(**updates):
    base = {
        "incident_id": "INC-1",
        "outcome": "ranking",
        "incomplete": False,
        "retest": {"status": "confirmed"},
        "claims": {"C1": {"evidence_id": "E1"}},
        "causes": [{"cause": "ranking", "level": "High", "claim_ids": ["C1"]}],
    }
    return {**base, **updates}


def make_plan(data=None, *, active=True):
    return propose(
        data or report(),
        get_spec(),
        fingerprint={"ranker_version": "v42"},
        verified_active={"ranking": active},
        targets={"ranking": {"target": "ranker v42 to v41", "params": {"expected_current": "v42", "to_version": "v41"}}},
    )


def test_verified_catalog_plan_is_deterministic_and_fingerprint_bound():
    plan = make_plan()
    assert plan and plan.hash == make_plan().hash
    assert len(plan.steps) == 1 and plan.steps[0].action == "ranker_config_rollback"
    assert plan.steps[0].rationale == ("C1",)
    assert (
        plan.hash
        != propose(
            report(),
            get_spec(),
            fingerprint={"ranker_version": "v43"},
            verified_active={"ranking": True},
            targets={"ranking": {"target": "ranker v42 to v41", "params": {"expected_current": "v42", "to_version": "v41"}}},
        ).hash
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"incomplete": True},
        {"retest": {"status": "recovered"}},
        {"outcome": "inconclusive"},
        {"outcome": "no_confirmed_drop"},
        {"outcome": "traffic_mix"},
        {"causes": [{"cause": "inventory", "level": "Low", "claim_ids": ["C1"]}]},
        {"causes": [{"cause": "restart_database", "level": "High", "claim_ids": ["C1"]}]},
    ],
)
def test_unsafe_or_unconfirmed_reports_never_create_plans(changes):
    assert make_plan(report(**changes)) is None


def test_no_plan_without_current_approved_targets_or_active_cause():
    assert make_plan(active=False) is None
    assert propose(report(), get_spec(), fingerprint={}, verified_active={"ranking": True}, targets={}) is None


def test_append_only_audit_protects_original_hash(tmp_path):
    path = tmp_path / "investigator.db"
    clock = FakeClock(datetime(2026, 1, 1, tzinfo=UTC))
    audit = AuditLog(path, clock)
    plan_hash = make_plan().hash
    audit.append("PLAN-1", plan_hash, "engineer", "proposed", {"step": 1})
    assert len(audit.entries("PLAN-1")) == 1
    with sqlite3.connect(path) as db:
        with pytest.raises(sqlite3.DatabaseError, match="append only"):
            db.execute("UPDATE audit_log SET plan_hash='bad'")
        with pytest.raises(sqlite3.DatabaseError, match="append only"):
            db.execute("DELETE FROM audit_log")
    assert audit.entries("PLAN-1")[0]["plan_hash"] == plan_hash
