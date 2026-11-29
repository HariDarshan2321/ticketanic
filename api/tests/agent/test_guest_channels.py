import hashlib
import hmac
import json

import pytest

from app.agent import guest_channels as gc
from app.agent.context import get_context_provider
from app.integrations import vonage
from app.integrations.notify import sign

SECRET = "relay-secret"
ANNA = "rsv-3eeb36b503f1"
BOOKING_REF = "5147351108"
SIG = "X-Ticketanic-Signature"


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.setenv("CHANNEL_WEBHOOK_SECRET", SECRET)
    gc.channel_settings.cache_clear()
    for store in (vonage.SENT, vonage.LAST_TASK, vonage.EVENTS):
        store.clear()


def _post(client, body: dict, secret: str | None = SECRET):
    raw = json.dumps(body).encode()
    headers = {"Content-Type": "application/json"}
    if secret is not None:
        headers[SIG] = sign(secret, raw)
    return client.post("/channels/inbound", content=raw, headers=headers)


def _msg(**kw):
    base = {"channel": "booking", "external_thread_id": "t-1", "text": "Any news on the heating?"}
    return base | kw


def test_unsigned_and_badly_signed_are_rejected(anon):
    assert _post(anon, _msg(reservation_id=ANNA), secret=None).status_code == 401
    assert _post(anon, _msg(reservation_id=ANNA), secret="wrong").status_code == 401


def test_no_secret_configured_rejects_everything(anon, monkeypatch):
    monkeypatch.setenv("CHANNEL_WEBHOOK_SECRET", "")
    gc.channel_settings.cache_clear()
    assert _post(anon, _msg(reservation_id=ANNA), secret="").status_code == 401


def test_signature_must_cover_the_body(anon):
    raw = json.dumps(_msg(reservation_id=ANNA)).encode()
    other = hmac.new(SECRET.encode(), raw + b" ", hashlib.sha256).hexdigest()
    response = anon.post("/channels/inbound", content=raw, headers={SIG: f"sha256={other}"})
    assert response.status_code == 401


def test_platform_booking_reference_maps_to_reservation_and_replies(anon):
    response = _post(anon, _msg(reservation_id=BOOKING_REF))
    assert response.status_code == 200
    body = response.json()
    assert body["reply_text"] and body["case_id"]
    assert gc.THREADS[("booking", "t-1")] == ANNA


def test_thread_seen_before_needs_no_reference(anon):
    _post(anon, _msg(reservation_id=BOOKING_REF))
    again = _post(anon, _msg(text="Thanks, one more question about checkout"))
    assert again.status_code == 200
    assert again.json()["reply_text"] != gc.ASK_LINE


def test_reference_from_another_platform_does_not_match(anon):
    body = _post(anon, _msg(channel="airbnb", reservation_id=BOOKING_REF)).json()
    assert body["handover"] and body["reply_text"] == gc.ASK_LINE


def test_code_request_never_returns_a_code(anon):
    body = _post(anon, _msg(reservation_id=BOOKING_REF, text="What is the door code?")).json()
    assert not any(ch.isdigit() for ch in body["reply_text"])


def test_unknown_thread_opens_one_handover_case_without_data(anon):
    first = _post(anon, _msg(external_thread_id="x-9", guest_name="Pat")).json()
    second = _post(anon, _msg(external_thread_id="x-9", text="hello?")).json()
    assert first["handover"] and first["reply_text"] == gc.ASK_LINE
    assert first["case_id"] == second["case_id"]


def test_channel_is_recorded_on_the_case(anon):
    case_id = _post(anon, _msg(channel="airbnb", reservation_id=ANNA)).json()["case_id"]
    provider = get_context_provider()
    talk = [e.data["guest_talk"] for e in provider.case_events if "guest_talk" in e.data]
    assert case_id and {t["label"] for t in talk} == {"Airbnb"}
    assert [t["from"] for t in talk] == ["guest", "agent"]


def _wa(client, number: str, text: str):
    body = {"message_uuid": f"u-{text}", "message_type": "text", "from": number, "text": text}
    return client.post("/webhooks/vonage/inbound", json=body)


def test_pending_field_task_wins_over_unknown_sender(anon):
    vonage.send_whatsapp("+491700000001", "Fix the lock", case_id="c-1", step_id="s1")
    _wa(anon, "+491700000001", "1")
    assert [e.kind for e in vonage.EVENTS] == ["field_reply"]
    assert vonage.EVENTS[0].payload["reply"] == "accept"
    assert len(vonage.SENT) == 1


def test_other_whatsapp_sender_gets_a_case_and_no_reply(anon):
    assert _wa(anon, "+491700000002", "My heating is broken").status_code == 200
    assert vonage.EVENTS == [] and vonage.SENT == []
    opened = [e for e in get_context_provider().case_events if e.type == "opened"]
    assert [e.data["title"] for e in opened] == ["Unknown sender via WhatsApp"]
