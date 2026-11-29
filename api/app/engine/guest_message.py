"""The guest's latest message on a case, with an English translation for staff."""

import json
from datetime import datetime

from app.contracts import Case, GuestMessage
from app.engine.mask import mask_text
from app.engine.store import Store
from app.extract.translate import translate_to_english


def with_guest_message(store: Store, case: Case, t: datetime) -> Case:
    rows = store.query(
        "SELECT payload, source_id FROM events WHERE kind = 'guest_msg' "
        "AND hasAny(entity_ids, {ids:Array(String)}) AND ts <= {t:DateTime64(3)} "
        "ORDER BY ts DESC, seq DESC LIMIT 1",
        {"ids": case.scope_ids, "t": t},
    )
    if not rows:
        return case
    text = mask_text(str(json.loads(rows[0]["payload"]).get("text") or ""))
    if not text:
        return case
    found = translate_to_english(text, rows[0]["source_id"])
    message = GuestMessage(
        text=text,
        language=found.language if found else None,
        translation=mask_text(found.english) if found else None,
    )
    return case.model_copy(update={"guest_message": message})
