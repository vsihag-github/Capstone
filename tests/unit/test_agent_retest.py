"""A re-test never reuses the trigger or interprets missing data as recovery."""

import sqlite3
from datetime import timedelta

from rca.agent.retest import run
from tools_fixture import AS_OF, FAULT_START, build, context


def test_post_trigger_fault_is_confirmed_on_final_new_data(tmp_path):
    folder = build(tmp_path)
    ctx = context(folder, as_of=FAULT_START + timedelta(minutes=20))
    try:
        result = run(ctx)
        assert result.status == "confirmed"
        assert result.start == (FAULT_START + timedelta(minutes=5)).isoformat()
        assert result.n > 0 and result.missing_buckets == 0
    finally:
        ctx.telemetry.close()


def test_no_post_trigger_final_bucket_waits(tmp_path):
    folder = build(tmp_path)
    ctx = context(folder, as_of=FAULT_START + timedelta(minutes=9))
    try:
        assert run(ctx).status == "waiting"
    finally:
        ctx.telemetry.close()


def test_missing_post_trigger_bucket_is_unavailable_not_recovered(tmp_path):
    folder = build(tmp_path)
    with sqlite3.connect(folder / "telemetry.db") as db:
        db.execute(
            "DELETE FROM minute_agg WHERE minute>=? AND minute<?",
            (FAULT_START.isoformat(timespec="minutes"), (FAULT_START + timedelta(minutes=10)).isoformat(timespec="minutes")),
        )
    ctx = context(folder, as_of=FAULT_START + timedelta(minutes=20))
    try:
        result = run(ctx)
        assert result.status == "unavailable" and result.missing_buckets == 1
    finally:
        ctx.telemetry.close()


def test_retest_of_recovered_drop_does_not_claim_confirmation(tmp_path):
    folder = build(tmp_path)
    ctx = context(folder, as_of=AS_OF)
    try:
        # A later trigger lands after the fault has ended: the test uses only its following buckets.
        ctx.incident = ctx.incident.__class__(
            onset=FAULT_START,
            trigger_bucket=FAULT_START + timedelta(hours=3),
            slices=("category:apparel",),
            started=FAULT_START,
        )
        result = run(ctx)
        assert result.status == "recovered"
    finally:
        ctx.telemetry.close()
