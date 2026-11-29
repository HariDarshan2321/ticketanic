import json
import logging

from pydantic import SecretStr

from app.settings import get_settings


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_health_reports_dependencies_without_secrets(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "gemini_api_key", SecretStr("gm-secret-123"))
    monkeypatch.setattr(settings, "gradium_api_key", SecretStr(""))
    body = client.get("/health").json()
    assert body["checks"]["gemini_key"] == "present"
    assert body["checks"]["gradium_key"] == "missing"
    assert body["checks"]["vonage"] in {"mocked", "real"}
    assert body["checks"]["clickhouse"] == "skipped (fixtures)"
    assert "gm-secret-123" not in json.dumps(body)


def test_root_logging_is_info_and_one_json_line():
    from app.main import JsonLogFormatter

    assert logging.getLogger().level == logging.INFO
    record = logging.LogRecord("ticketanic.x", logging.INFO, "f", 1, "latency_ms=%d", (42,), None)
    line = JsonLogFormatter().format(record)
    assert "\n" not in line
    assert json.loads(line) == {
        "severity": "INFO",
        "logger": "ticketanic.x",
        "message": "latency_ms=42",
    }


def test_access_log_drops_the_query_string():
    import logging

    from app.main import _DropQuery

    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        "",
        0,
        '%s - "%s %s HTTP/%s" %d',
        ("1.2.3.4", "POST", "/webhooks/vonage/inbound?t=secret", "1.1", 200),
        None,
    )
    _DropQuery().filter(record)
    assert "secret" not in record.getMessage()
