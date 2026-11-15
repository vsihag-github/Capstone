"""The change log of the seven days of history (plan step 3): the routine changes a real team's log would hold.

These come from `spec/changes.toml` (promotions, deploys, releases, the half-hourly inventory feed runs) and from the ranker
versions inside the history (`spec/ranker.toml`). None of them changes anything the investigator measures, so the metrics of the
history need no state for them: they are rows of the log, nothing more. Faults add their own rows when they are injected.
"""

from datetime import datetime, timedelta

from rca.shop.world import World

AUTHORS = {
    "promotion": "merchandising",
    "deploy": "release-bot",
    "app_release": "mobile-release",
    "feed_sync": "inventory-feed",
    "ranker_config": "search-relevance",
}


def background_changes(
    world: World, start: datetime, end: datetime
) -> list[tuple[datetime, str, str, str | None, str | None, str]]:
    """(time, type, target, from, to, note) of every routine change from `start` up to `end`, oldest first."""
    spec, rows = world.spec, []
    for entry in spec.changes.changes:
        rows.append(
            (
                start + timedelta(hours=entry.at_hours),
                entry.type,
                entry.service or entry.category or entry.type,
                None,
                None,
                entry.text,
            )
        )
    feed = spec.changes.feed_runs
    moment = start + timedelta(minutes=feed.offset_minutes)
    while moment < end:
        rows.append((moment, "feed_sync", "inventory-feed", None, None, feed.text))
        moment += timedelta(minutes=feed.every_minutes)
    versions = spec.ranker.versions
    for before, version in zip(versions, versions[1:], strict=False):
        if version.at_hours >= 0:  # earlier ones were made before the history began
            rows.append(
                (start + timedelta(hours=version.at_hours), "ranker_config", "ranker", before.id, version.id, version.note)
            )
    return sorted((row for row in rows if start <= row[0] < end), key=lambda row: row[0])


def write_background_changes(world: World, start: datetime, end: datetime) -> int:
    """Publish the routine changes to the change log, in time order so the ids run with time. Returns how many were written; a log
    that already has rows is left alone, so a second backfill cannot double it."""
    if world.telemetry.changes():
        return 0
    rows = background_changes(world, start, end)
    for moment, kind, target, before, after, note in rows:
        world.telemetry.publish_change(kind, target, before, after, AUTHORS[kind], note, ts=moment)
    return len(rows)
