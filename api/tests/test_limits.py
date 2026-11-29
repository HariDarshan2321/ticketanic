from fastapi.testclient import TestClient

from app.limits import MAX_FORM_BYTES, MAX_HEADERS, MAX_QUERY_PARAMS
from app.main import app

client = TestClient(app)


def test_normal_request_passes() -> None:
    assert client.get("/health").status_code == 200


def test_too_many_query_params_is_413() -> None:
    qs = "&".join(f"p{i}=1" for i in range(MAX_QUERY_PARAMS + 1))
    assert client.get(f"/health?{qs}").status_code == 413


def test_query_params_at_limit_pass() -> None:
    qs = "&".join(f"p{i}=1" for i in range(MAX_QUERY_PARAMS))
    assert client.get(f"/health?{qs}").status_code == 200


def test_too_many_headers_is_431() -> None:
    headers = {f"x-h{i}": "1" for i in range(MAX_HEADERS + 1)}
    assert client.get("/health", headers=headers).status_code == 431


def test_oversized_form_is_413() -> None:
    body = "a=" + "x" * (MAX_FORM_BYTES + 1)
    r = client.post(
        "/health", content=body, headers={"content-type": "application/x-www-form-urlencoded"}
    )
    assert r.status_code == 413


def test_guest_photo_sized_multipart_is_not_blocked() -> None:
    from app.limits import RequestLimits

    headers = [
        (b"content-type", b"multipart/form-data; boundary=x"),
        (b"content-length", str(2 * 1024 * 1024).encode()),
    ]
    assert RequestLimits._check({"headers": headers, "query_string": b""}) is None
