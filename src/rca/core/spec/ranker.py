"""spec/ranker.toml: the ranker's settings, allowed ranges, and the version history v1 to v41 (plan step 1)."""

from pydantic import Field

from rca.core.spec.base import Frozen


class RankerSetting(Frozen):
    normal: float
    min: float
    max: float


class RankerVersion(Frozen):
    id: str
    at_hours: float  # hours from the start of the 7-day history; negative means before it began
    note: str
    changes: dict[str, float] = Field(alias="set")  # "set" in the file; renamed so it does not shadow the builtin


class RankerSpec(Frozen):
    settings: dict[str, RankerSetting]
    versions: list[RankerVersion]

    def normal(self) -> dict[str, float]:
        return {name: setting.normal for name, setting in self.settings.items()}

    def replay(self) -> list[dict[str, float]]:
        """The full settings after each version, in order: v1 sets the starting values, later ones change a few."""
        current: dict[str, float] = {}
        history = []
        for version in self.versions:
            current = {**current, **version.changes}
            history.append(dict(current))
        return history

    def current(self) -> dict[str, float]:
        return self.replay()[-1]
