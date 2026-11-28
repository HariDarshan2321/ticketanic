"""unit -> building -> property -> city, linked by `parent` = `pmsId` of the layer above (E2)."""

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from app.loader.pack import Pack, read_pack
from app.settings import get_settings

PREFIX_TYPE = {
    "cty": "city",
    "prp": "property",
    "bld": "building",
    "unt": "unit",
    "rsv": "reservation",
    "sml": "lock",
    "slc": "access_code",
    "kne": "knowledge",
}


def entity_type(entity_id: str) -> str:
    return PREFIX_TYPE.get(entity_id.split("-", 1)[0], "other")


@dataclass
class Hierarchy:
    parents: dict[str, str] = field(default_factory=dict)
    names: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_records(
        cls, layers: list[dict[str, Any]], extra: dict[str, str] | None = None
    ) -> "Hierarchy":
        by_pms = {r["pmsId"]: r["resourceId"] for r in layers}
        h = cls()
        for r in layers:
            rid = r["resourceId"]
            if r.get("parent") in by_pms:
                h.parents[rid] = by_pms[r["parent"]]
            h.names[rid] = (r.get("profile") or {}).get("name") or r.get("city") or rid
        h.parents.update(extra or {})
        return h

    @classmethod
    def from_pack(cls, pack: Pack) -> "Hierarchy":
        extra = {r["resourceId"]: r["unitResourceId"] for r in pack["reservations.json"]}
        for unit in pack["units.json"]:
            for step in (unit.get("accessInfo") or {}).get("checkInSteps") or []:
                lock_id = (step.get("lock") or {}).get("smartLockResourceId")
                if lock_id:
                    extra.setdefault(lock_id, unit["resourceId"])
        return cls.from_records(pack["properties.json"] + pack["units.json"], extra)

    def parent(self, entity_id: str) -> str | None:
        return self.parents.get(entity_id)

    def ancestors(self, entity_id: str) -> list[str]:
        """Nearest first, e.g. unit -> [building, property, city]."""
        out: list[str] = []
        current = self.parents.get(entity_id)
        while current and current not in out:
            out.append(current)
            current = self.parents.get(current)
        return out

    def find(self, entity_id: str, type_: str) -> str | None:
        """The entity itself or its closest ancestor of the given type."""
        for candidate in [entity_id, *self.ancestors(entity_id)]:
            if entity_type(candidate) == type_:
                return candidate
        return None

    def with_ancestors(self, entity_ids: list[str]) -> list[str]:
        out: list[str] = []
        for eid in entity_ids:
            for candidate in [eid, *self.ancestors(eid)]:
                if candidate not in out:
                    out.append(candidate)
        return out


@lru_cache
def get_hierarchy() -> Hierarchy:
    return Hierarchy.from_pack(read_pack(get_settings().data_dir))


def ancestors(entity_id: str) -> list[str]:
    return get_hierarchy().ancestors(entity_id)
