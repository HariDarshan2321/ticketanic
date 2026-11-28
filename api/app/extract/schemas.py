"""Structured-output schemas sent to Gemini (A3)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.contracts.common import BERLIN

Weekday = Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def _berlin(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=BERLIN)
    return value


class EmailFact(BaseModel):
    building_ref: str = Field(description="Building or part of it, as named in the email.")
    attribute: str = Field(description="snake_case, e.g. heating, hot_water, door_code.")
    new_value: str
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    until_is_estimate: bool = Field(default=False, description="True for 'ca.' / 'about'.")
    summary: str = Field(description="One short English line, e.g. 'heating off Sat 08:00-16:00'.")

    _tz = field_validator("valid_from", "valid_until")(_berlin)


class EmailFacts(BaseModel):
    facts: list[EmailFact]
    summary: str


class Claim(BaseModel):
    attribute: str
    value: str
    entity_hint: str | None = Field(default=None, description="Room, device or place named.")


class Promise(BaseModel):
    text: str
    due: datetime | None = None
    by: Literal["guest", "staff"] = Field(description="Who made the promise.")

    _tz = field_validator("due")(_berlin)


class MessageClaims(BaseModel):
    speaker: Literal["guest", "staff", "field", "bot"]
    claims: list[Claim]
    promises: list[Promise]
    is_thanks: bool = Field(description="Only thanks / all good, nothing left to do.")


class Change(BaseModel):
    attribute: str
    new_value: str


class JobNoteFacts(BaseModel):
    unit: str | None = None
    what_changed: list[Change]
    fault_code: str | None = None
    follow_up: str | None = None


class FieldReply(BaseModel):
    accepted: bool | None = Field(description="null when the reply does not say.")
    done: bool
    facts: list[Change]
    issues: list[str]


class OnCallWindow(BaseModel):
    start: datetime
    end: datetime

    _tz = field_validator("start", "end")(_berlin)


class Availability(BaseModel):
    on_call_windows: list[OnCallWindow]
    weekdays: list[Weekday] = Field(description="Regular working days.")
    city: str | None = None

    def on_call_at(self, at: datetime) -> bool:
        return any(w.start <= at < w.end for w in self.on_call_windows)
