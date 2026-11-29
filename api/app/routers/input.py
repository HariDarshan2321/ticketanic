"""Live staff input (E10): staff post a new event, the engine re-plans."""

from fastapi import APIRouter, HTTPException, status

from app.auth.session import STAFF_ONLY
from app.contracts import Event, InputRequest, InputResponse
from app.engine.fixture_state import get_fixture_state
from app.engine.mask import mask_record, mask_text
from app.settings import SNAPSHOT_AT, get_settings

router = APIRouter(tags=["engine"], dependencies=STAFF_ONLY)

KIND_TO_EVENT = {
    "guest_message": "guest_msg",
    "device_value": "device",
    "booking": "booking",
    "note": "staff_input",
}


@router.post("/input", response_model=InputResponse)
def post_input(body: InputRequest):
    if not get_settings().use_fixtures:
        from app.engine.clock import get_clock
        from app.engine.live_input import InputError, build
        from app.engine.store import MESSAGE_COLS

        clock = get_clock()
        clock.refresh()
        with clock.lock:
            t = clock.t
            try:
                event, facts, messages = build(body, clock.store, t, clock.hierarchy)
            except InputError as exc:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
            clock.store.insert_facts(facts)
            clock.store.insert_rows("messages", MESSAGE_COLS, messages)
            changed = clock.ingest(event)
        shown = event.model_copy(update={"payload": mask_record(event.payload)})
        return InputResponse(event=shown, cases_changed=changed)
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
    fx = get_fixture_state()
    event = event.model_copy(update={"ts": fx.t})
    label = body.text or f"{body.attribute or body.kind}: {body.value or ''}".strip()
    changed = fx.ingest(entity_ids, mask_text(label), f"input-{body.kind}")
    shown = event.model_copy(update={"payload": mask_record(event.payload)})
    return InputResponse(event=shown, cases_changed=changed)
