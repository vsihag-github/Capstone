"""The human report form, checked on the server (plan step 4, section 7; edge cases EC-H1, EC-H2, EC-H3).

The form has no free-text field: a name, an area (three choices), when the drop started, one of five things noticed, and a key
that makes pressing the button twice harmless. Every problem is returned at once so the form can show all the reasons, and
nothing is created unless there are none.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from rca.detector.incidents import Cell, Report
from rca.telemetry import reader
from rca.telemetry.schema import CELL_KEYS

NAME_MIN, NAME_MAX = 2, 60
KEY_MAX = 100
HISTORY_HOURS = 24
NOTICED = (
    "fewer add-to-carts",
    "fewer clicks on results",
    "search slow or failing",
    "results look wrong or missing",
    "something else",
)
AREA_FIELDS = {"category": "category", "device": "device", "query": "qtype"}  # the form's name for each cell dimension


@dataclass(frozen=True)
class FieldError:
    field: str
    message: str


class ReportRefused(Exception):
    def __init__(self, errors: list[FieldError]):
        super().__init__("; ".join(f"{e.field}: {e.message}" for e in errors))
        self.errors = errors


def area_choices(cells: list[Cell]) -> dict[str, list[str]]:
    """What each area field may be: "all", or one of the values the shop has."""
    return {
        field: ["all", *sorted({cell[CELL_KEYS.index(dimension)] for cell in cells})] for field, dimension in AREA_FIELDS.items()
    }


def check(raw: dict, now: datetime, data_begin: datetime | None, cells: list[Cell]) -> Report:
    """A report from what the form sent, or a `ReportRefused` listing every reason. `now` and `data_begin` are naive UTC."""
    errors: list[FieldError] = []
    name = _name(raw.get("name"), errors)
    area = _area(raw, cells, errors)
    started = _started(raw.get("started_at"), now, data_begin, errors)
    noticed = raw.get("noticed")
    if noticed not in NOTICED:
        errors.append(FieldError("noticed", f"Choose what you noticed: {', '.join(NOTICED)}."))
    key = str(raw.get("idempotency_key") or "").strip()
    if not key or len(key) > KEY_MAX:
        errors.append(FieldError("idempotency_key", f"A request key of 1 to {KEY_MAX} characters is required."))
    if errors:
        raise ReportRefused(errors)
    return Report(name, area, started, noticed, key, now)


def _name(value, errors: list[FieldError]) -> str:
    name = value.strip() if isinstance(value, str) else ""
    if not name:
        errors.append(FieldError("name", "Enter your name."))
    elif len(name) < NAME_MIN:
        errors.append(FieldError("name", f"The name must be at least {NAME_MIN} characters."))
    elif len(name) > NAME_MAX:
        errors.append(FieldError("name", f"The name must be at most {NAME_MAX} characters."))
    return name


def _area(raw: dict, cells: list[Cell], errors: list[FieldError]) -> dict[str, str]:
    area = {}
    for field, allowed in area_choices(cells).items():
        value = raw.get(field, "all")
        if value not in allowed:
            errors.append(FieldError(field, f"Choose a {field} from: {', '.join(allowed)}."))
        area[field] = value
    return area


def _started(value, now: datetime, data_begin: datetime | None, errors: list[FieldError]) -> datetime:
    try:
        started = reader.naive_utc(datetime.fromisoformat(value))
    except (TypeError, ValueError):
        errors.append(FieldError("started_at", "Choose when the drop started."))
        return now
    earliest = now - timedelta(hours=HISTORY_HOURS)
    if started > now:
        errors.append(FieldError("started_at", "The start time cannot be in the future."))
    elif data_begin is None:
        errors.append(FieldError("started_at", "There is no shop data yet, so a report cannot be placed in time."))
    elif started < data_begin and data_begin >= earliest:
        errors.append(FieldError("started_at", f"There is no data before {data_begin:%Y-%m-%d %H:%M} UTC."))
    elif started < earliest:
        errors.append(FieldError("started_at", f"The start time cannot be more than {HISTORY_HOURS} hours ago."))
    return started
