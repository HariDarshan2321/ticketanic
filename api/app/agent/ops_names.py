"""Display names for ids: tool results carry names, replies never show raw ids."""

import json
import logging
import re
from collections.abc import Iterable
from functools import cache
from typing import Any

from app import fixtures
from app.contracts import Case
from app.settings import get_settings

log = logging.getLogger("ticketanic.ops")

PACK_FILES = ("units.json", "properties.json", "cleaning_and_repairs.json", "reservations.json")
ENTITY_ID = re.compile(r"\b(?:c|bld|unt|prp|cty|rsv|sml)-[0-9a-f]{6,}\b")
TEAM_KEY = re.compile(
    r"\b(?:guest_comm_de_at|property_management_de|guest_experience|central_ops|"
    r"property_management_lead)\b"
)
_EMPTY_PARENS = re.compile(r"\s*\(\s*\)")
_TICKS = re.compile(r"`([^`]*)`")


@cache
def _pack() -> dict[str, dict[str, Any]]:
    """The full data pack when present on disk (richer than the bundled fixtures)."""
    out: dict[str, dict[str, Any]] = {}
    root = get_settings().data_dir
    for name in PACK_FILES:
        path = root / name
        if not path.exists():
            continue
        try:
            rows = json.loads(path.read_text())
        except (OSError, ValueError):
            log.warning("ops names: could not read %s", name)
            continue
        if isinstance(rows, list):
            out[name] = {r.get("resourceId") or str(r.get("jobId")): r for r in rows}
    return out


def records() -> dict[str, dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    src = fixtures.sources()
    pack = _pack()
    for name in PACK_FILES:
        merged[name] = {**src.get(name, {}), **pack.get(name, {})}
    merged["people.json"] = src.get("people.json", {})
    return merged


def team_name(key: str | None) -> str:
    if not key:
        return ""
    for p in records()["people.json"].values():
        if p.get("type") == "Team" and p.get("name") == key:
            return (p.get("description") or "").split(".")[0].strip() or _humanise(key)
    return _humanise(key)


def _humanise(key: str) -> str:
    return key.replace("_", " ").title()


def _property_of(layer: dict[str, Any], rec: dict[str, Any]) -> dict[str, Any] | None:
    pms = (rec.get("pmsId") or "").split(".")
    prefix = ".".join(pms[:2])
    return next(
        (p for p in layer.values() if p.get("layer") == "property" and p.get("pmsId") == prefix),
        None,
    )


def _address(prop: dict[str, Any] | None) -> str | None:
    return (((prop or {}).get("profile") or {}).get("address") or {}).get("fullAddress")


def place(entity_id: str | None) -> dict[str, str]:
    """Names for a unit, building, property or city id; empty values are left out."""
    if not entity_id:
        return {}
    recs = records()
    props = recs["properties.json"]
    unit = recs["units.json"].get(entity_id)
    rec = unit or props.get(entity_id)
    if rec is None:
        return {}
    out: dict[str, str] = {}
    if unit:
        out["unit"] = (unit.get("profile") or {}).get("name") or unit.get("sku") or ""
    prop = rec if rec.get("layer") == "property" else _property_of(props, rec)
    if prop:
        out["property"] = (prop.get("profile") or {}).get("name") or ""
        out["address"] = _address(prop) or ""
        city = next(
            (
                c
                for c in props.values()
                if c.get("layer") == "city"
                and c.get("pmsId") == (prop.get("pmsId") or "").split(".")[0]
            ),
            None,
        )
        if city:
            out["city"] = city.get("city") or ""
    elif rec.get("layer") == "city":
        out["city"] = rec.get("city") or ""
    return {k: v for k, v in out.items() if v}


def unit_of(case: Case) -> str | None:
    recs = records()
    for sid in case.scope_ids:
        if sid in recs["units.json"]:
            return sid
        unit = (recs["reservations.json"].get(sid) or {}).get("unitResourceId")
        if unit:
            return unit
    return None


def case_place(case: Case) -> dict[str, str]:
    """Where a case is: unit, property, address, city; falls back to the building id."""
    out = place(unit_of(case)) or place(case.building_id)
    if not out and case.building_id:
        out = _building_only(case.building_id)
    if case.city:
        out.setdefault("city", case.city)
    return out


def _building_only(building_id: str) -> dict[str, str]:
    props = records()["properties.json"]
    b = props.get(building_id)
    if not b:
        return {}
    prop = _property_of(props, b)
    return {
        k: v
        for k, v in {
            "property": ((prop or {}).get("profile") or {}).get("name", ""),
            "address": _address(prop) or "",
        }.items()
        if v
    }


def label_for(entity_id: str) -> str:
    p = place(entity_id)
    return p.get("unit") or p.get("property") or p.get("city") or ""


def humanise_reply(text: str) -> str:
    """Replace entity ids and team keys with display names; drop ids that have none."""
    text = re.sub(r"\s*\(\s*`?c-[0-9a-f]{6,}`?\s*\)", "", text)
    text = re.sub(r"(?i)\b(case)\s+`?c-[0-9a-f]{6,}`?", lambda m: m.group(1), text)
    text = re.sub(r"`?\bc-[0-9a-f]{6,}\b`?", "", text)

    def swap(m: re.Match[str]) -> str:
        return label_for(m.group(0))

    text = _TICKS.sub(lambda m: ENTITY_ID.sub(swap, m.group(1)), text)
    text = ENTITY_ID.sub(swap, text)
    text = TEAM_KEY.sub(lambda m: team_name(m.group(0)), text)
    text = _EMPTY_PARENS.sub("", text)
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def kinds_of(department: str | None) -> str:
    return "cleaning" if department == "housekeeping" else "repair"


def unit_jobs(unit_id: str, kinds: Iterable[str] | None = None) -> list[dict[str, Any]]:
    want = {k.lower() for k in kinds or [] if k}
    rows = [
        r
        for r in records()["cleaning_and_repairs.json"].values()
        if r.get("unitResourceId") == unit_id
        and (not want or kinds_of(r.get("department")) in want or r.get("department") in want)
    ]
    return sorted(rows, key=lambda r: (r.get("scheduledDate") or "", r.get("scheduledTime") or ""))
