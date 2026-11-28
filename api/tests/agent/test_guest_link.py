import io
import struct
import zlib

import pytest
from fastapi.testclient import TestClient

from app.agent.context import get_context_provider
from app.agent.photos import MAX_BYTES, PhotoError, clean, photo_store
from app.auth import guest_link
from app.main import app

ANNA = "rsv-3eeb36b503f1"
ANNA_CASE = "c-3b9f04e1d2a7"


def _png(extra: bytes = b"") -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data)
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + extra
        + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00"))
        + chunk(b"IEND", b"")
    )


def _png_with_exif() -> bytes:
    data = b"Exif\x00\x00GPS 52.52N 13.40E"
    crc = zlib.crc32(b"eXIf" + data)
    return _png(struct.pack(">I", len(data)) + b"eXIf" + data + struct.pack(">I", crc))


def _jpeg_with_exif() -> bytes:
    app0 = (
        b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00" + b"\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    )
    exif = b"Exif\x00\x00GPS 52.52N"
    app1 = b"\xff\xe1" + struct.pack(">H", len(exif) + 2) + exif
    return b"\xff\xd8" + app0 + app1 + b"\xff\xda\x00\x08scandata\xff\xd9"


def _link(rsv: str = ANNA, ttl: int = 3600) -> str:
    claim = guest_link.mint(rsv, ttl)
    return guest_link.sign(claim.reservation_id, claim.expires_at)


# --- token ------------------------------------------------------------------------------------


def test_token_round_trip():
    claim = guest_link.verify(_link())
    assert claim is not None and claim.reservation_id == ANNA


def test_token_expired():
    claim = guest_link.mint(ANNA, 60, now=1_000)
    token = guest_link.sign(claim.reservation_id, claim.expires_at)
    assert guest_link.verify(token, now=1_030) is not None
    assert guest_link.verify(token, now=1_061) is None


def test_token_forged_payload_or_signature():
    token = _link()
    payload, _, sig = token.partition(".")
    other = guest_link.sign("rsv-198d6c3f0eda", 9_999_999_999).partition(".")[0]
    assert guest_link.verify(f"{other}.{sig}") is None
    assert guest_link.verify(f"{payload}.{sig[:-2]}AA") is None
    assert guest_link.verify("garbage") is None
    assert guest_link.verify("") is None


def test_token_depends_on_session_secret(monkeypatch):
    token = _link()
    monkeypatch.setenv("SESSION_SECRET", "another-secret")
    from app.settings import get_settings

    get_settings.cache_clear()
    assert guest_link.verify(token) is None


def test_forged_link_is_a_friendly_404(anon):
    response = anon.get("/g/not-a-real-token")
    assert response.status_code == 404
    assert response.json() == {"detail": "This link is not valid any more."}


def test_unknown_reservation_link_is_404(anon):
    assert anon.get(f"/g/{_link('rsv-doesnotexist')}").status_code == 404


def test_mint_is_staff_only(anon, client):
    assert TestClient(app).post(f"/guest-links/{ANNA}").status_code == 401
    body = client.post(f"/guest-links/{ANNA}").json()
    assert body["path"] == f"/g/{body['token']}"
    assert guest_link.verify(body["token"]).reservation_id == ANNA


def test_stay_view(anon):
    body = anon.get(f"/g/{_link()}").json()
    assert body["guest_name"] and body["flat_name"] and body["arrival_date"]


# --- photos -----------------------------------------------------------------------------------


def test_clean_strips_png_exif():
    kind, data = clean(_png_with_exif(), "image/png")
    assert kind == "image/png" and b"eXIf" not in data and b"GPS" not in data
    assert data.endswith(b"IEND\xaeB`\x82")


def test_clean_strips_jpeg_exif():
    kind, data = clean(_jpeg_with_exif(), "image/jpeg")
    assert kind == "image/jpeg" and b"Exif" not in data and b"JFIF" in data
    assert data.endswith(b"scandata\xff\xd9")


@pytest.mark.parametrize(
    ("data", "declared"),
    [
        (b"<html><script>alert(1)</script></html>", "image/png"),  # fake magic bytes
        (_png(), "image/jpeg"),  # declared type does not match content
        (b"GIF89a....", "image/gif"),  # wrong type
        (_png(), "text/html"),
    ],
)
def test_clean_rejects(data, declared):
    with pytest.raises(PhotoError):
        clean(data, declared)


def test_clean_rejects_too_big():
    with pytest.raises(PhotoError, match="5 MB"):
        clean(_png() + b"\x00" * MAX_BYTES, "image/png")


def test_upload_rejects_wrong_type_and_size(anon):
    url = f"/g/{_link()}/report"
    html = {"photo": ("x.png", io.BytesIO(b"<html></html>"), "image/png")}
    assert anon.post(url, data={"text": "broken"}, files=html).status_code == 415
    big = {"photo": ("x.png", io.BytesIO(_png() + b"\x00" * MAX_BYTES), "image/png")}
    assert anon.post(url, data={"text": "broken"}, files=big).status_code == 413


# --- report + status --------------------------------------------------------------------------


def test_report_opens_case_with_evidence_and_photo(anon, client):
    photo = {"photo": ("leak.png", io.BytesIO(_png_with_exif()), "image/png")}
    response = anon.post(
        f"/g/{_link()}/report",
        data={"text": "Water is leaking under the sink", "language": "de-DE"},
        files=photo,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["priority"] == "high"
    assert body["line"].startswith("Wir kümmern uns") and body["case_id"] in body["line"]

    events = [e for e in get_context_provider().case_events if e.case_id == body["case_id"]]
    opened = next(e for e in events if e.type == "opened")
    labels = [e["label"] for e in opened.data["evidence"]]
    assert "Guest said: Water is leaking under the sink" in labels
    photo_ref = next(e for e in opened.data["evidence"] if e["source_file"] == "guest_photos")
    assert next(e for e in events if e.type == "assigned").data["team"] == "property_management_de"

    served = client.get(f"/guest-photos/{photo_ref['source_id']}")
    assert served.status_code == 200
    assert served.headers["content-type"] == "image/png"
    assert served.headers["content-disposition"] == "inline"
    assert served.headers["x-content-type-options"] == "nosniff"
    assert b"GPS" not in served.content
    assert TestClient(app).get(f"/guest-photos/{photo_ref['source_id']}").status_code == 401


def test_danger_raises_priority(anon):
    body = anon.post(
        f"/g/{_link()}/report", data={"text": "Smell of gas in the kitchen", "danger": "true"}
    ).json()
    assert body["priority"] == "urgent"
    assert "now" in body["line"]


def test_status_view_leaks_nothing_internal(anon):
    token = _link()
    case_id = anon.post(f"/g/{token}/report", data={"text": "Wifi is not working"}).json()[
        "case_id"
    ]
    for cid in (case_id, ANNA_CASE):
        body = anon.get(f"/g/{token}/cases/{cid}").json()
        assert set(body) <= {"case_id", "state", "next_update_by", "guest_line"}
        flat = str(body)
        assert "+49" not in flat and "••••" not in flat and "team" not in flat


def test_status_view_refuses_other_reservations_case(anon):
    token = _link()
    case_id = anon.post(f"/g/{token}/report", data={"text": "Door is broken"}).json()["case_id"]
    other = _link("rsv-198d6c3f0eda")
    assert anon.get(f"/g/{other}/cases/{case_id}").status_code == 404


def test_report_rate_limited_per_token(anon):
    token = _link()
    codes = [
        anon.post(f"/g/{token}/report", data={"text": f"Problem {i}"}).status_code for i in range(6)
    ]
    assert codes == [200] * 5 + [429]
    assert (
        anon.post(f"/g/{_link('rsv-198d6c3f0eda')}/report", data={"text": "x"}).status_code == 200
    )


@pytest.fixture(autouse=True)
def _clean_photos():
    yield
    photo_store.clear()
