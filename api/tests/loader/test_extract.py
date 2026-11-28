from app.loader.extract import comparable_attributes, night_window


def test_backup_code_from_notes_and_kb_text(pack):
    unit = next(u for u in pack["units.json"] if u["resourceId"] == "unt-04d1cfc2733a")
    kb = next(k for k in pack["knowledge.json"] if k["resourceId"] == "kne-c0ef2ad3446e")
    notes = comparable_attributes(unit["operationalInfo"]["notes"])["backup_code"]
    body = comparable_attributes(kb["latestRevision"]["bodyMarkdown"])["backup_code"]
    assert notes.isdigit() and body.isdigit() and notes != body


def test_text_without_a_code_yields_nothing():
    assert "backup_code" not in comparable_attributes(
        "Key boxes in the bike room, code per apartment is in the check-in guide."
    )


def test_night_window_only_when_it_wraps_midnight():
    assert night_window("Night phone 23:00 to 07:00, Fri to Sun") == ("23:00", "07:00")
    assert night_window("Shifts 07:00 to 23:00 every day. 23:00 to 07:00 on call") == (
        "23:00",
        "07:00",
    )
    assert night_window("Mon to Fri 08:00 to 18:00") is None
