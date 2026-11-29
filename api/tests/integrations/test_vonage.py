import asyncio
import hashlib
import json
import time
from types import SimpleNamespace

import httpx
import jwt
import pytest

from app.integrations import stt, vonage

SECRET = "signature-secret-of-32-characters!"


@pytest.fixture(autouse=True)
def clean_state():
    for store in (vonage.SENT, vonage.LAST_TASK, vonage.DELIVERY, vonage.EVENTS):
        store.clear()
    yield
    stt.set_backend(stt.mock_transcribe)


def _signed(body: dict, secret: str = SECRET) -> tuple[bytes, dict[str, str]]:
    raw = json.dumps(body).encode()
    claims = {
        "iss": "Vonage",
        "iat": int(time.time()),
        "payload_hash": hashlib.sha256(raw).hexdigest(),
    }
    token = jwt.encode(claims, secret, algorithm="HS256")
    return raw, {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


class FakeMessages:
    def __init__(self):
        self.sent = []

    def send(self, message):
        self.sent.append(message)
        return SimpleNamespace(message_uuid="real-uuid")


def test_normalise_number():
    assert vonage.normalise_number("+49 151 2345-678") == "491512345678"
    assert vonage.normalise_number("0049151") == "49151"


def test_send_whatsapp_mock_records_and_does_not_log_text(env, caplog):
    caplog.set_level("INFO")
    sent = vonage.send_whatsapp("+491512345678", "keybox 4711", case_id="c-1", step_id="s1")
    assert sent.mocked and sent.message_uuid.startswith("mock-")
    assert [sent] == vonage.SENT
    assert vonage.LAST_TASK["491512345678"] == sent
    assert "4711" not in caplog.text and "491512345678" not in caplog.text


def test_send_whatsapp_real_uses_sandbox_host(vonage_keys, monkeypatch):
    vonage_keys(vonage_mock="false", vonage_whatsapp_sandbox_number="+14157386102")
    fake = FakeMessages()
    hosts = []

    def fake_client(api_host=None):
        hosts.append(api_host)
        return SimpleNamespace(messages=fake)

    monkeypatch.setattr(vonage, "client", fake_client)
    sent = vonage.send_whatsapp("+491512345678", "Change the batteries")
    assert not sent.mocked and sent.message_uuid == "real-uuid"
    assert hosts == ["messages-sandbox.nexmo.com"]
    assert fake.sent[0].to == "491512345678"
    assert fake.sent[0].from_ == "14157386102"


def test_mock_flag_wins_over_keys(vonage_keys):
    vonage_keys(vonage_mock="true")
    assert vonage.messages_mocked()


@pytest.mark.parametrize(
    ("text", "reply"),
    [("1", "accept"), (" Ja! ", "accept"), ("2", "cannot"), ("nein", "cannot"), ("maybe", "other")],
)
def test_classify_reply(text, reply):
    assert vonage.classify_reply(text) == reply


def test_check_signature_valid(env):
    env(vonage_signature_secret=SECRET)
    raw, headers = _signed({"a": 1})
    vonage.check_signature(headers["Authorization"], raw)


@pytest.mark.parametrize(
    "case", ["missing", "wrong_secret", "tampered", "garbage", "basic"], ids=str
)
def test_check_signature_rejects(env, case):
    env(vonage_signature_secret=SECRET)
    raw, headers = _signed(
        {"a": 1}, "other-secret-of-32-characters!!!" if case == "wrong_secret" else SECRET
    )
    auth = {
        "missing": None,
        "garbage": "Bearer not.a.jwt",
        "basic": "Basic abc",
    }.get(case, headers["Authorization"])
    body = b'{"a": 2}' if case == "tampered" else raw
    with pytest.raises(vonage.SignatureError):
        vonage.check_signature(auth, body)


def _token(claims: dict, algorithm: str = "HS256") -> str:
    return jwt.encode(claims, None if algorithm == "none" else SECRET, algorithm=algorithm)


@pytest.mark.filterwarnings("ignore::jwt.warnings.InsecureKeyLengthWarning")
@pytest.mark.parametrize("algorithm", ["none", "HS512"])
def test_check_signature_rejects_other_algorithms(env, algorithm):
    env(vonage_signature_secret=SECRET)
    raw = b'{"a": 1}'
    token = _token({"payload_hash": hashlib.sha256(raw).hexdigest()}, algorithm)
    with pytest.raises(vonage.SignatureError):
        vonage.check_signature(f"Bearer {token}", raw)


def test_check_signature_requires_payload_hash(env):
    env(vonage_signature_secret=SECRET)
    token = _token({"iss": "Vonage", "iat": int(time.time())})
    with pytest.raises(vonage.SignatureError):
        vonage.check_signature(f"Bearer {token}", b'{"forged": true}')


def test_unsigned_allowed_only_in_mock_mode(vonage_keys):
    vonage.check_signature(None, b"{}")
    vonage_keys(vonage_mock="false")
    with pytest.raises(vonage.SignatureError):
        vonage.check_signature(None, b"{}")


def test_inbound_text_reply_emits_field_reply(client, env):
    vonage.send_whatsapp("491512345678", "task", case_id="c-1", step_id="s1")
    body = {
        "message_uuid": "in-1",
        "message_type": "text",
        "channel": "whatsapp",
        "from": "491512345678",
        "to": "14157386102",
        "timestamp": "2026-11-28T21:10:00Z",
        "text": "1",
    }
    assert client.post("/webhooks/vonage/inbound", json=body).json() == {"ok": True}
    [event] = vonage.EVENTS
    assert event.kind == "field_reply"
    assert event.payload["reply"] == "accept"
    assert event.payload["case_id"] == "c-1" and event.payload["step_id"] == "s1"
    assert event.source_id == "in-1"
    assert event.ts.utcoffset().total_seconds() == 3600


def test_inbound_voice_note_emits_field_voice_without_download_in_mock(client, env, monkeypatch):
    async def fail_download(url):
        raise AssertionError("must not download in mock mode")

    monkeypatch.setattr(vonage, "download_audio", fail_download)
    vonage.send_whatsapp("491512345678", "task", case_id="c-1", step_id="s1")
    body = {
        "message_uuid": "in-2",
        "message_type": "audio",
        "from": "491512345678",
        "audio": {"url": "https://api.nexmo.com/v3/media/abc"},
    }
    assert client.post("/webhooks/vonage/inbound", json=body).status_code == 200
    [event] = vonage.EVENTS
    assert event.kind == "field_voice"
    assert event.payload["transcript"] == stt.MOCK_TRANSCRIPT


def test_voice_note_real_downloads_and_transcribes(vonage_keys, monkeypatch):
    vonage_keys(vonage_mock="false")
    seen = {}

    async def fake_download(url):
        seen["url"] = url
        return b"ogg-bytes"

    async def fake_stt(audio, language):
        seen["audio"], seen["language"] = audio, language
        return "Batterien gewechselt"

    monkeypatch.setattr(vonage, "download_audio", fake_download)
    stt.set_backend(fake_stt)
    msg = vonage.InboundMessage.parse(
        {
            "message_uuid": "in-3",
            "message_type": "audio",
            "from": "49151",
            "audio": {"url": "https://x"},
        }
    )
    event = asyncio.run(vonage.voice_note_event(msg))
    assert seen == {"url": "https://x", "audio": b"ogg-bytes", "language": "de"}
    assert event.payload["transcript"] == "Batterien gewechselt"


def test_download_audio_rejects_http():
    with pytest.raises(ValueError):
        asyncio.run(vonage.download_audio("http://evil.example/a.ogg"))


def test_download_audio_fetches_with_timeout(env, monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        assert "authorization" not in request.headers
        return httpx.Response(200, content=b"audio")

    real = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw)
    )
    assert asyncio.run(vonage.download_audio("https://api.nexmo.com/v3/media/x")) == b"audio"


def test_inbound_rejects_bad_signature(client, env):
    env(vonage_signature_secret=SECRET)
    response = client.post(
        "/webhooks/vonage/inbound",
        json={"message_type": "text", "text": "1"},
        headers={"Authorization": "Bearer bad"},
    )
    assert response.status_code == 401
    assert vonage.EVENTS == []


def test_inbound_accepts_signed_request(client, env):
    env(vonage_signature_secret=SECRET)
    vonage.send_whatsapp("49151", "task", case_id="c-1", step_id="s1")
    raw, headers = _signed({"message_type": "text", "text": "2", "from": "49151"})
    response = client.post("/webhooks/vonage/inbound", content=raw, headers=headers)
    assert response.status_code == 200
    assert vonage.EVENTS[0].payload["reply"] == "cannot"


def test_inbound_ignores_other_types(client, env):
    assert (
        client.post("/webhooks/vonage/inbound", json={"message_type": "image"}).status_code == 200
    )
    assert vonage.EVENTS == []


def test_status_records_delivery(client, env):
    body = {"message_uuid": "m-1", "status": "delivered"}
    assert client.post("/webhooks/vonage/status", json=body).status_code == 200
    assert vonage.DELIVERY == {"m-1": "delivered"}


def test_status_rejects_bad_signature(client, env):
    env(vonage_signature_secret=SECRET)
    response = client.post("/webhooks/vonage/status", json={"status": "read"})
    assert response.status_code == 401


TOKEN = "sandbox-url-token-of-enough-length-1234"


def test_unsigned_webhook_passes_with_the_url_token(vonage_keys):
    vonage_keys(vonage_mock="false", vonage_signature_secret=SECRET, vonage_webhook_token=TOKEN)
    vonage.check_webhook(None, b"{}", TOKEN)


@pytest.mark.parametrize("url_token", [None, "", "wrong-token"])
def test_unsigned_webhook_without_the_right_token_is_rejected(vonage_keys, url_token):
    vonage_keys(vonage_mock="false", vonage_signature_secret=SECRET, vonage_webhook_token=TOKEN)
    with pytest.raises(vonage.SignatureError):
        vonage.check_webhook(None, b"{}", url_token)


def test_url_token_is_ignored_when_not_configured(vonage_keys):
    vonage_keys(vonage_mock="false", vonage_signature_secret=SECRET)
    with pytest.raises(vonage.SignatureError):
        vonage.check_webhook(None, b"{}", "")


def test_signed_webhook_still_needs_a_valid_signature(vonage_keys):
    vonage_keys(vonage_mock="false", vonage_signature_secret=SECRET, vonage_webhook_token=TOKEN)
    raw, headers = _signed({"a": 1}, secret="other-secret-of-32-characters!!!!")
    with pytest.raises(vonage.SignatureError):
        vonage.check_webhook(headers["Authorization"], raw, TOKEN)


def test_sandbox_inbound_route_accepts_the_url_token(client, vonage_keys):
    vonage_keys(vonage_mock="false", vonage_signature_secret=SECRET, vonage_webhook_token=TOKEN)
    body = {"message_uuid": "in-9", "message_type": "text", "from": "491512345678", "text": "1"}
    assert client.post(f"/webhooks/vonage/inbound?t={TOKEN}", json=body).status_code == 200
    assert client.post("/webhooks/vonage/inbound?t=nope", json=body).status_code == 401
