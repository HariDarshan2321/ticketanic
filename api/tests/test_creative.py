import json
import re

from fastapi.testclient import TestClient

from app import fixtures
from app.routers.creative import EVAL_RESULTS, build_meter


def _codes() -> set[str]:
    blob = json.dumps(fixtures.sources())
    return set(re.findall(r"(?i)(?:code|keybox)[^0-9]{0,40}(\d{3,8})", blob))


def test_night_brief_is_staff_only(anon: TestClient):
    assert anon.get("/briefs/night").status_code == 401
    assert anon.get("/metrics/truth").status_code == 401
    assert anon.get("/briefs/night/audio").status_code == 401


def test_night_brief_facts_and_no_codes(client: TestClient):
    body = client.get("/briefs/night", params={"at": "22:00"}).json()
    text = body["text"]
    assert "Daniel at 23:30" in text
    assert "On call tonight: Marek Nowak." in text
    assert "keybox is not verified" in text
    assert not re.search(r"\d{4,}", text)
    assert not any(code in text for code in _codes())
    assert body["dropped"] == 0


def test_night_brief_says_verified_only_when_step_done(client: TestClient, monkeypatch):
    cases = [c.model_copy(deep=True) for c in fixtures.cases()]
    for c in cases:
        for s in c.steps:
            if "keybox" in s.text.lower():
                s.state = "done"
    monkeypatch.setattr(fixtures, "cases", lambda: cases)
    text = client.get("/briefs/night", params={"at": "22:00"}).json()["text"]
    assert "The backup keybox is verified." in text


def test_night_brief_audio_mock_is_empty(client: TestClient):
    res = client.get("/briefs/night/audio", params={"at": "22:00"})
    assert res.status_code == 200
    assert res.text == ""


def test_truth_numbers_match_fixture_evidence(client: TestClient):
    rows = json.loads((fixtures.FIXTURE_DIR / "truth.json").read_text())
    body = client.get("/metrics/truth").json()
    assert body["chats"] == len(rows) == 14
    assert body["arbio_wrong"] == sum(r["contradiction"] is not None for r in rows) == 3
    results = json.loads(EVAL_RESULTS.read_text())["results"]
    failed = {r["id"] for r in results if not all(r["checks"].values())}
    graded = [r for r in body["rows"] if r["ticketanic_wrong"] is not None]
    assert body["ticketanic_graded"] == len(graded)
    assert body["ticketanic_wrong"] == sum(bool(set(r["eval_cases"]) & failed) for r in graded)
    assert all(r["contradiction"]["source_id"] for r in body["rows"] if r["arbio_wrong"])
    assert body["flipped_after_kb_fix"] is None


def test_truth_flipped_counts_approved_fix_for_wrong_chat():
    fix = fixtures.kb_fixes()[0]
    meter = build_meter([fix])
    linked = [r for r in meter.rows if r.kb_fix_id]
    assert linked and all(r.kb_fix_id == fix.entry_id for r in linked)
    assert meter.flipped_after_kb_fix == sum(
        r.ticketanic_wrong is False for r in linked if r.arbio_wrong
    )
    assert meter.flipped_after_kb_fix == 1
