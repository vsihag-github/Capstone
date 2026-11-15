"""Common base for every specification model: read-only, and an unknown key is an error (a typo must not pass silently)."""

from pydantic import BaseModel, ConfigDict


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)
