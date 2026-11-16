"""change_log and config_diff (plan step 5): what was published, and which ranker settings differ between two versions.

The change log is what a team would see. Its notes are free text and are untrusted: they are cleaned and cut here, and marked so.
A log that cannot be read is an error ("change log unavailable"); a log that can be read and holds nothing in the window is an
answer ("no changes recorded"). They are different things and are never confused (EC-B4).
"""

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta

from rca.core.constants import TOOL_LIMITS
from rca.telemetry import reader
from rca.tools.base import Result, Status, ToolArgs, ToolContext, ToolError, WindowArgs, clean_text, tool


def parse_ts(text: str) -> datetime:
    """A published timestamp (the world writes them with a zone) as the naive UTC the tables and the tools use."""
    return reader.naive_utc(datetime.fromisoformat(text))


def minutes_before(onset: datetime | None, moment: datetime) -> float | None:
    return None if onset is None else (reader.naive_utc(onset) - moment).total_seconds() / 60


# ---------------------------------------------------------------------------------------------------------------- change_log
def describe_change(ctx: ToolContext, change: dict) -> dict:
    """One change as the screen and the labelling see it: the note cleaned, cut and marked untrusted, and its place in time
    against the onset (minutes before it; negative is after) and whether that falls inside the alignment window."""
    alignment = ctx.spec.thresholds.alignment
    gap = minutes_before(ctx.incident.onset, change["time"])
    return {
        "id": change["id"],
        "time": change["time"].isoformat(timespec="seconds"),
        "type": change["type"],
        "target": change["target"],
        "from": change["from"],
        "to": change["to"],
        "author": change["author"],
        "note": clean_text(change["note"], TOOL_LIMITS.change_note_chars),
        "untrusted": True,
        "minutes_before_onset": gap,
        "aligned": gap is not None and -alignment.after_minutes <= gap <= alignment.before_minutes,
    }


class ChangeLogArgs(WindowArgs):
    types: list[str] | None = None


def change_rows(ctx: ToolContext, start: datetime, end: datetime, types: list[str] | None = None) -> list[dict]:
    """The changes with start <= time <= end, oldest first (ties by id). Raises sqlite3.Error if the log cannot be read."""
    rows = ctx.telemetry.execute(
        "SELECT id, ts, type, target, from_value, to_value, author, note FROM change_log "
        "WHERE ts >= ? AND ts < ? ORDER BY ts, id",
        (start.isoformat(), (end + timedelta(seconds=1)).isoformat()),
    ).fetchall()
    found = []
    for change_id, ts, kind, target, before, after, author, note in rows:
        moment = parse_ts(ts)
        if start <= moment <= min(end, ctx.as_of) and (types is None or kind in types):
            found.append(
                {
                    "id": change_id,
                    "time": moment,
                    "type": kind,
                    "target": target,
                    "from": before,
                    "to": after,
                    "author": author,
                    "note": note,
                }
            )
    return sorted(found, key=lambda c: (c["time"], c["id"]))


@tool("change_log", ChangeLogArgs, provides=("change_minutes_before_onset",))
def change_log(ctx: ToolContext, args: ChangeLogArgs) -> Result:
    start, end = ctx.window(args.start, args.end)
    known = ctx.spec.changes.types.all
    unknown = sorted(set(args.types or []) - set(known))
    if unknown:
        raise ToolError(f"there is no change type {unknown[0]!r}; the types are {', '.join(known)}")
    try:
        found = change_rows(ctx, start, end, args.types)
    except sqlite3.Error as err:
        reason = clean_text(f"the change log is unavailable: {err}", TOOL_LIMITS.summary_chars)
        return Result.without(Status.ERROR, reason, (start, end), data={"source_status": "unavailable", "changes": []})
    shown = [describe_change(ctx, change) for change in found]
    aligned = [(abs(c["minutes_before_onset"]), c["time"], c["minutes_before_onset"]) for c in shown if c["aligned"]]
    numbers = {"n_changes": len(found), "n_aligned": len(aligned)}
    if aligned:
        numbers["change_minutes_before_onset"] = min(aligned)[2]
    what = f" of type {', '.join(args.types)}" if args.types else ""
    if not found:
        summary = f"No changes{what} recorded from {start:%H:%M} to {end:%H:%M}; the change log is available"
    else:
        last = shown[-1]
        summary = (
            f"{len(found)} change(s){what} from {start:%H:%M} to {end:%H:%M}; latest: {last['type']} at {last['time'][11:16]}"
        )
        if aligned:
            summary += f", {numbers['change_minutes_before_onset']:.0f} minutes before the onset"
    data = {"source_status": "available", "changes": shown}
    return Result(Status.OK, "", summary, numbers, data, (start, end))


# ---------------------------------------------------------------------------------------------------------------- config_diff
@dataclass(frozen=True)
class Version:
    id: str
    time: datetime
    settings: dict[str, float]
    author: str
    note: str


def ranker_versions(ctx: ToolContext) -> list[Version]:
    """Every ranker version published by the as-of time, oldest first. A version later than that does not exist for the tools."""
    rows = ctx.telemetry.execute("SELECT id, ts, settings, author, note FROM config_versions WHERE kind = 'ranker'").fetchall()
    found = [Version(i, parse_ts(ts), json.loads(settings), author, note) for i, ts, settings, author, note in rows]
    visible = [v for v in found if v.time <= ctx.as_of]
    return sorted(visible, key=lambda v: (v.time, len(v.id), v.id))


def default_versions(ctx: ToolContext, versions: list[Version]) -> tuple[Version, Version | None]:
    """(current, previous). Normally the two newest versions. After a rollback, which publishes a change but no version, the
    current one is the version the newest ranker change points at. The change log is only used to see a rollback: the newest
    version is found without it, because the entry of a bad release may be exactly what is missing from the log."""
    latest, by_id = versions[-1], {v.id: v for v in versions}
    try:
        later = [
            c for c in change_rows(ctx, latest.time + timedelta(seconds=1), ctx.as_of, ["ranker_config"]) if c["to"] in by_id
        ]
    except sqlite3.Error:
        later = []
    if later:
        newest = later[-1]
        return by_id[newest["to"]], by_id.get(newest["from"])
    return latest, versions[-2] if len(versions) > 1 else None


class ConfigDiffArgs(ToolArgs):
    to_version: str | None = None
    from_version: str | None = None


def _describe(version: Version) -> dict:
    return {"id": version.id, "time": version.time.isoformat(timespec="seconds"), "author": version.author,
            "note": clean_text(version.note, TOOL_LIMITS.change_note_chars), "untrusted": True}  # fmt: skip


@tool("config_diff", ConfigDiffArgs, provides=("max_setting_change_pct", "n_settings_changed"))
def config_diff(ctx: ToolContext, args: ConfigDiffArgs) -> Result:
    versions = ranker_versions(ctx)
    if not versions:
        return Result.without(Status.NO_DATA, "no ranker version has been published")
    by_id = {v.id: v for v in versions}
    for asked in (args.to_version, args.from_version):
        if asked is not None and asked not in by_id:
            raise ToolError(f"there is no ranker version {asked!r}; the versions run from {versions[0].id} to {versions[-1].id}")
    current, previous = default_versions(ctx, versions)
    new = by_id[args.to_version] if args.to_version else current
    old = by_id[args.from_version] if args.from_version else previous
    if old is None:
        return Result.without(Status.NO_DATA, f"there is no version before {new.id} to compare it with")
    changes = []
    for name in sorted(set(old.settings) | set(new.settings)):
        before, after = old.settings.get(name), new.settings.get(name)
        if before == after:
            continue
        relative = abs(after - before) / abs(before) if before else 1.0
        changes.append({"setting": name, "old": before, "new": after, "change_pct": relative * 100})
    largest = max(changes, key=lambda c: c["change_pct"], default=None)
    numbers = {"n_settings_changed": len(changes), "max_setting_change_pct": largest["change_pct"] if largest else 0.0}
    if largest:
        summary = (
            f"ranker {new.id} against {old.id}: {len(changes)} setting(s) changed, largest {largest['setting']} "
            f"{largest['old']:g} to {largest['new']:g} ({largest['change_pct']:.0f}%)"
        )
    else:
        summary = f"ranker {new.id} and {old.id} have the same settings"
    data = {"to": _describe(new), "from": _describe(old), "changes": changes}
    return Result(Status.OK, "", summary, numbers, data)
