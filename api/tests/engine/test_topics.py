import pytest

from app.engine.cards import approved_cards, match_card
from app.engine.cases import cases_at
from app.engine.pipeline import run_pipeline
from app.engine.topics import classify_topic, topic_of_messages
from app.rules.runner import Hit
from tests.rules.helpers import SNAPSHOT

CASES = {  # reservation in the pack -> card its unread chat must open with
    "rsv-02979f46a940": "mould_reported",
    "rsv-20f03ee86992": "late_checkout",
    "rsv-972e641d2606": "pet_request",
    "rsv-42e3c5922f83": "stay_extension",
    "rsv-3a2725a885d0": "pests_reported",
}


@pytest.mark.parametrize(
    ("text", "topic"),
    [
        ("black Schimmel im Bad", "mould"),
        ("Bites and small bugs in the bed", "pests"),
        ("Wanzen im Bett", "pests"),
        ("a police officer came because of noise", "noise"),
        ("Die Polizei war da", "noise"),
        ("Darf ich meinen Hund mitbringen?", "pets"),
        ("Können wir bitte bis 13 Uhr bleiben?", "late_checkout"),
        ("Could I stay one more week?", "extension"),
        ("Die Wohnung ist schmutzig", "dirty"),
        ("the flat is not clean", "dirty"),
        ("Thank you, see you", ""),
    ],
)
def test_topic_keywords(text: str, topic: str):
    assert classify_topic(text) == topic


def test_newest_message_with_a_topic_wins():
    assert topic_of_messages(["We do open the window", "black mould in the bathroom"]) == "mould"
    assert topic_of_messages(["we are fine", "thanks"]) == ""


def test_topic_cards_each_own_one_topic():
    cards = [c for c in approved_cards() if c.trigger_rule == "E9"]
    topics = [c.match["topic"] for c in cards]
    assert len(cards) >= 7 and len(topics) == len(set(topics))


def test_unread_chats_open_with_their_topic_card(store):
    run_pipeline(store, SNAPSHOT)
    opened = {
        c.scope_ids[0]: c
        for c in cases_at(store, SNAPSHOT)
        if c.lane == "above" and c.status == "open"
    }
    assert {rsv: opened[rsv].card_id for rsv in CASES} == CASES
    assert "rsv-614d8e71fba3" not in opened  # "Danke, war super!" opens nothing
    assert opened["rsv-02979f46a940"].steps and opened["rsv-02979f46a940"].guest_line


def test_a_chat_without_topic_stays_generic():
    hit = Hit(rule="E9", scope="reservation", scope_ids=["x"], evidence=[], data={"topic": ""})
    assert match_card(hit) is None
