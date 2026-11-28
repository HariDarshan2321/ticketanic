from fastapi import APIRouter

from app import fixtures
from app.contracts import SourceRecord
from app.routers._stub import not_found, require_fixtures

router = APIRouter(prefix="/sources", tags=["engine"])


@router.get("/{file}/{source_id}", response_model=SourceRecord)
def get_source(file: str, source_id: str):
    # TODO(E11): read the raw record from the loaded data pack; mask codes by role.
    require_fixtures("E11")
    record = fixtures.sources().get(file, {}).get(source_id)
    if record is None:
        raise not_found(f"{file}/{source_id}")
    return SourceRecord(file=file, id=source_id, record=record)
