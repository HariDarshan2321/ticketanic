"""Raw data-pack record behind an evidence chip, with codes masked."""

from functools import lru_cache
from typing import Any

from fastapi import APIRouter

from app import fixtures
from app.auth.session import STAFF_ONLY
from app.contracts import SourceRecord
from app.engine.mask import mask_record
from app.loader.pack import PACK_FILES, read_pack
from app.routers._stub import not_found
from app.settings import get_settings

router = APIRouter(prefix="/sources", tags=["engine"], dependencies=STAFF_ONLY)

ID_KEYS = ("resourceId", "_id", "id", "jobId")


@lru_cache
def _index() -> dict[str, dict[str, dict[str, Any]]]:
    """file -> record id -> record, for every record (and nested record) in the data pack."""
    pack = read_pack(get_settings().data_dir)
    index: dict[str, dict[str, dict[str, Any]]] = {}

    def walk(file: str, value: Any) -> None:
        if isinstance(value, dict):
            for key in ID_KEYS:
                if value.get(key) is not None:
                    index[file].setdefault(str(value[key]), value)
                    break
            for child in value.values():
                walk(file, child)
        elif isinstance(value, list):
            for child in value:
                walk(file, child)

    for name in PACK_FILES:
        index[name] = {}
        walk(name, pack[name])
    for situation in pack["situations.json"]:
        for i, item in enumerate(situation.get("whatCanStillHappen") or [], start=1):
            index["situations.json"][f"rpl-{situation['id'].lower()}-{i:02d}"] = item
    return index


@router.get("/{file}/{source_id}", response_model=SourceRecord)
def get_source(file: str, source_id: str):
    if get_settings().use_fixtures:
        record = fixtures.sources().get(file, {}).get(source_id)
    else:
        record = _index().get(file, {}).get(source_id)
    if record is None:
        raise not_found(f"{file}/{source_id}")
    # TODO(E11): unmask codes for roles that may see them.
    return SourceRecord(file=file, id=source_id, record=mask_record(record))
