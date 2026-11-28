from fastapi import APIRouter

from app.auth.session import STAFF_ONLY
from app.contracts import Event, InputRequest, InputResponse
from app.routers._stub import require_fixtures
from app.settings import SNAPSHOT_AT

router = APIRouter(tags=["engine"], dependencies=STAFF_ONLY)

KIND_TO_EVENT = {
    "guest_message": "guest_msg",
    "device_value": "device",
    "booking": "booking",
    "note": "staff_input",
}


@router.post("/input", response_model=InputResponse)
def post_input(body: InputRequest):
    # TODO(E10): validate, write the event to ClickHouse, run rules -> case engine.
    require_fixtures("E10")
    entity_ids = [i for i in (body.reservation_id, body.entity_id) if i]
    payload = body.model_dump(exclude={"kind", "payload"}, exclude_none=True) | body.payload
    event = Event(
        ts=SNAPSHOT_AT,
        seq=0,
        kind=KIND_TO_EVENT[body.kind],
        entity_ids=entity_ids,
        payload=payload,
        source_file="input",
        source_id="fixture",
        actor="staff",
    )
    return InputResponse(event=event, cases_changed=[])
