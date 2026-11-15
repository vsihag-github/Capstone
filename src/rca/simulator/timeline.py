"""`simulate_range` (plan step 3, section 4): a stretch of time with an optional incident, simulated by the backfill engine.

`rca backfill` calls it with no incident, and calibration and the step 11 generators call it with one. An incident is injected
through the real `Operator` (so the faults are exactly the ones a demo would cause, scheduled starts, recoveries and all) while a
simulated clock walks forward a minute at a time; every distinct state the shop passes through becomes one `Segment`, and the
engine then simulates all of them at once. Nothing here knows what any fault does: it only watches the world change.
"""

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta

from rca.core.spec.incidents import Incident
from rca.shop.operator import Operator
from rca.shop.world import World
from rca.simulator.backfill import Backfill, Segment, segment_from_world, state_fingerprint
from rca.telemetry.aggregates import Aggregates

STEP = timedelta(minutes=1)  # how finely the walk looks for a change of state (a fault may start 5 minutes in)


def state_timeline(
    world: World,
    end: datetime,
    operator: Operator | None = None,
    incident: Incident | None = None,
    incident_at: datetime | None = None,
) -> list[Segment]:
    """The segments from the world's clock now to `end`. With no incident that is one segment, and the clock is left alone. With
    one, the clock (which must be a fake one, as only a test or a tool may move time) walks to `end` a minute at a time; the
    incident is injected at `incident_at` and the operator ticks, so scheduled starts and recoveries happen when they should."""
    start = world.clock.now()
    if incident is None:
        return [segment_from_world(world, start, end)]
    if operator is None or incident_at is None:
        raise ValueError("an incident needs the operator that injects it and the time to inject it")

    done: list[Segment] = []
    state = {"open": segment_from_world(world, start, end), "seen": state_fingerprint(world)}

    def close_if_changed() -> None:
        """If the shop is now in a different state, the segment that was open ends here and a new one begins."""
        current = state_fingerprint(world)
        if current != state["seen"]:
            moment = world.clock.now()
            done.append(replace(state["open"], end=moment))
            state["open"], state["seen"] = segment_from_world(world, moment, end), current

    injected = False
    while world.clock.now() < end:
        if not injected and world.clock.now() >= incident_at:
            operator.inject(incident.id, "calibration", incident)
            injected = True
            close_if_changed()  # a fault that starts at once changes the shop at this very moment
        world.clock.advance(min(STEP, end - world.clock.now()).total_seconds())
        operator.tick()
        close_if_changed()
    return [*done, state["open"]]


def simulate_range(
    engine: Backfill,
    world: World,
    end: datetime,
    seed: int,
    sink: Aggregates,
    operator: Operator | None = None,
    incident: Incident | None = None,
    incident_at: datetime | None = None,
    on_chunk: Callable[[datetime], None] | None = None,
) -> list[tuple[str, dict]]:
    """Simulate from the world's clock to `end` into `sink`, with `incident` (if any) injected at `incident_at`. Returns the
    hourly snapshots (hour, statistics)."""
    return engine.run(state_timeline(world, end, operator, incident, incident_at), seed, sink, on_chunk)
