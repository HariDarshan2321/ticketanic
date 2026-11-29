import hashlib
import hmac
import json

import httpx

from app.contracts import Case, Owner
from app.integrations import notify as hub
from app.integrations.notify import SIGNATURE_HEADER, build_event, notify

SLACK = "https://hooks.slack.test/T1/B2/xyz"
HOOK = "https://hub.test/in"


def _case(**over) -> Case:
    base = dict(
        case_id="c-1",
        title="Keypad dead, code 2580 for guest",
        lane="below",
        scope="unit",
        scope_ids=["u1"],
        priority="urgent",
        owner=Owner(team="pm", person="Sam"),
        next_step="Change battery, door code 1937#",
        status="open",
        steps=[],
        evidence=[],
        history=[],
    )
    return Case(**{**base, **over})


def _recorder(status: int = 200):
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(status)

    return calls, httpx.MockTransport(handler)


def test_not_configured_makes_no_call(env):
    env()
    calls, transport = _recorder()
    notify(build_event(_case(), "opened"), transport=transport)
    assert calls == []


def test_slack_block_kit_payload_without_codes(env):
    env(slack_webhook_url=SLACK, web_origin="https://app.test")
    calls, transport = _recorder()
    notify(build_event(_case(), "opened"), transport=transport)
    (req,) = calls
    body = json.loads(req.content)
    raw = req.content.decode()
    assert "2580" not in raw and "1937" not in raw
    assert body["blocks"][0]["type"] == "header"
    assert "Sam" in raw and "urgent" in raw and "Change battery" in raw
    assert body["blocks"][-1]["elements"][0]["url"] == "https://app.test/cases/c-1"


def test_webhook_json_is_signed(env):
    env(outbound_webhook_url=HOOK, outbound_webhook_secret="s3cret")
    calls, transport = _recorder()
    notify(build_event(_case(), "escalated", "not accepted"), transport=transport)
    (req,) = calls
    expected = "sha256=" + hmac.new(b"s3cret", req.content, hashlib.sha256).hexdigest()
    assert req.headers[SIGNATURE_HEADER] == expected
    body = json.loads(req.content)
    assert body["kind"] == "escalated" and body["priority"] == "urgent"
    assert "2580" not in req.content.decode()


def test_http_url_is_refused(env):
    env(outbound_webhook_url="http://hub.test/in")
    calls, transport = _recorder()
    notify(build_event(_case(), "closed"), transport=transport)
    assert calls == []


def test_timeout_and_http_errors_do_not_raise(env, caplog):
    env(slack_webhook_url=SLACK, outbound_webhook_url=HOOK)

    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("slow", request=request)

    notify(build_event(_case(), "opened"), transport=httpx.MockTransport(boom))
    _, transport = _recorder(500)
    notify(build_event(_case(), "opened"), transport=transport)
    assert "2580" not in caplog.text and SLACK not in caplog.text


def test_notify_case_swallows_channel_errors(monkeypatch):
    from app.engine.actions import notify_case

    def raising(_event):
        raise RuntimeError("down")

    monkeypatch.setattr(hub, "notify", raising)
    notify_case(_case(), "closed")
