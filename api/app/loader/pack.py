"""Read the Arbio data pack from disk."""

import json
from dataclasses import dataclass
from datetime import date, datetime, time
from functools import cached_property
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

PACK_FILES = (
    "properties.json",
    "units.json",
    "reservations.json",
    "conversations.json",
    "knowledge.json",
    "people.json",
    "smart_locks.json",
    "cleaning_and_repairs.json",
    "emails.json",
    "situations.json",
)


@dataclass(frozen=True)
class Pack:
    data_dir: Path
    meta: dict[str, Any]
    files: dict[str, Any]

    def __getitem__(self, name: str) -> Any:
        return self.files[name]

    @cached_property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.meta.get("timezone", "Europe/Berlin"))

    @cached_property
    def snapshot(self) -> datetime:
        return parse_ts(self.meta["snapshotAt"])

    def local(self, day: str, at: str | None) -> datetime:
        """Wall-clock date + 'HH:MM' in the pack's timezone."""
        hh, mm = (at or "00:00").split(":")[:2]
        return datetime.combine(date.fromisoformat(day), time(int(hh), int(mm)), tzinfo=self.tz)


def parse_ts(value: str) -> datetime:
    ts = datetime.fromisoformat(value)
    if ts.tzinfo is None:
        raise ValueError(f"timestamp without timezone: {value}")
    return ts


def read_pack(data_dir: Path) -> Pack:
    if not (data_dir / "_meta.json").exists():
        raise FileNotFoundError(f"no data pack at {data_dir}; run `make fetch-data`")
    meta = json.loads((data_dir / "_meta.json").read_text())
    files = {name: json.loads((data_dir / name).read_text()) for name in PACK_FILES}
    return Pack(data_dir=data_dir, meta=meta, files=files)
