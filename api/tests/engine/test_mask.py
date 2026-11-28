import re

from app.engine.mask import MASK, mask_record, mask_text

FOUR_DIGITS_NEAR_CODE = re.compile(r"(?i)(code|pin|passw)\D{0,40}\d{4}")


def test_masks_codes_in_free_text():
    for text in [
        "Your personal code for all doors: 081441",
        "**Code November 2026: 4471#**",
        "Neuer Türcode 1234 ab Montag",
        "the code is 4471",
        "Backup keybox in bike room, code 2580 (changed 10/2026?).",
    ]:
        masked = mask_text(text)
        assert MASK in masked and not FOUR_DIGITS_NEAR_CODE.search(masked), masked


def test_leaves_times_and_prices_alone():
    text = "Check-in from 15:00, taxi about 55 to 70 EUR."
    assert mask_text(text) == text


def test_every_message_and_kb_entry_in_the_pack_is_masked(pack):
    texts = [m["body"] for c in pack["conversations.json"] for m in c.get("messages") or []]
    texts += [k["latestRevision"]["bodyMarkdown"] for k in pack["knowledge.json"]]
    for text in texts:
        assert not FOUR_DIGITS_NEAR_CODE.search(mask_text(text)), text[:80]


def test_access_code_records_hide_the_code(pack):
    record = pack["smart_locks.json"]["accessCodes"][0]
    assert mask_record(record)["code"] == MASK
