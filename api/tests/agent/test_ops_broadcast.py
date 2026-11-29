import json

import pytest

from app.agent.context import get_context_provider
from app.agent.ops_tools import OpsTools, ToolError
from app.contracts import SessionUser

TOOL = "message_building_guests"


@pytest.fixture
def tools():
    get_context_provider().events.clear()
    yield OpsTools(SessionUser(name="Mia", role="staff"))
    get_context_provider().events.clear()


def test_plan_names_guests_and_channels(tools):
    clean, prompt, cid = tools.plan(TOOL, {"building": "Kanalblick", "text": "Door is broken."})
    assert cid is None
    assert clean["building_id"].startswith("bld-")
    assert "Send this to 1 guests in Kanalblick (1 direct)" in prompt
    assert "Door is broken." in prompt


def test_run_logs_one_mocked_message_per_staying_guest(tools):
    clean, _, _ = tools.plan(TOOL, {"building": "kanalblick", "text": "Door is broken."})
    outcome = tools.run(TOOL, clean)
    events = get_context_provider().events
    assert [e.kind for e in events] == ["bot_msg"]
    assert events[0].payload == {
        "text": "Door is broken.",
        "channel": "direct",
        "delivery": "mocked",
    }
    assert events[0].actor == "Mia"
    assert events[0].entity_ids[0].startswith("rsv-")
    sent = json.loads(outcome.result)["sent"]
    assert sent == [{"guest": sent[0]["guest"], "channel": "direct"}]
    assert outcome.label == "Sent to 1 guests in Kanalblick"


def test_unknown_building(tools):
    with pytest.raises(ToolError, match="no building called Atlantis"):
        tools.plan(TOOL, {"building": "Atlantis", "text": "Hi"})


def test_empty_text(tools):
    with pytest.raises(ToolError, match="empty"):
        tools.plan(TOOL, {"building": "Kanalblick", "text": "   "})


def test_channel_ids_read_like_staff_say_them():
    from app.agent.ops_tools import channel_label

    assert channel_label("bookingcom") == "Booking.com"
    assert channel_label("airbnbOfficial") == "Airbnb"
    assert channel_label(None) == "direct"
