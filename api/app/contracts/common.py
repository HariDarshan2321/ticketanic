"""Base contract (extra fields forbidden), timezone, timestamps and evidence."""

from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

BERLIN = ZoneInfo("Europe/Berlin")

Ts = AwareDatetime


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Evidence(Contract):
    label: str
    source_file: str
    source_id: str
    url: str | None = Field(default=None, description="External link, e.g. a Tavily result.")
