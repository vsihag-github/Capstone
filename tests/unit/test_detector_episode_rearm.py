"""An operator episode can observe new alarms even when old monitors remained in alarm."""

from datetime import UTC, timedelta

from incident_fixture import make_loop
from rca.detector.cusum import CusumState
from rca.telemetry import reader
from telemetry_fixture import START


def test_rearms_once_at_first_full_bucket_after_injection(synthetic_history, tmp_path):
    at = (START + timedelta(days=7, hours=12, minutes=2)).replace(tzinfo=UTC)
    loop = make_loop(synthetic_history, tmp_path, at)
    engine = loop.detector
    state = engine.states["all"]
    state.cusum = CusumState(s=10, in_alarm=True)
    engine.begin_episode(at)
    boundary = reader.floor_to(at.replace(tzinfo=None), 5) + timedelta(minutes=5)
    assert engine._episode_boundary == boundary
    engine._bucket(loop.manager.monitors["all"], state, boundary - timedelta(minutes=5), 0, 0, True)
    assert state.cusum.in_alarm
    engine._bucket(loop.manager.monitors["all"], state, boundary, 0, 0, True)
    assert not state.cusum.in_alarm
    state.cusum = CusumState(s=7, in_alarm=True)
    engine.begin_episode(at)  # the worker replays markers on every poll
    engine._bucket(loop.manager.monitors["all"], state, boundary + timedelta(minutes=5), 0, 0, True)
    assert state.cusum.in_alarm
