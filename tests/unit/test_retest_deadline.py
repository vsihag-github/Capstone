"""A queued injection's re-test is timed from detection, not from the injected marker."""

from datetime import UTC, datetime, timedelta

from rca.agent.runner import retest_deadline


def test_delayed_detector_alarm_gets_its_own_retest_window():
    queued = "2026-11-24T13:52:29+00:00"
    alert = datetime(2026, 11, 24, 14, 5, tzinfo=UTC)
    deadline = retest_deadline(alert, queued)
    assert deadline == datetime(2026, 11, 24, 14, 15)
    assert datetime(2026, 11, 24, 14, 5, 58) < deadline


def test_fallback_for_manual_report_without_detector_alert():
    queued = "2026-11-24T13:52:29+00:00"
    assert retest_deadline(None, queued) == datetime.fromisoformat(queued).replace(tzinfo=None) + timedelta(minutes=10)
