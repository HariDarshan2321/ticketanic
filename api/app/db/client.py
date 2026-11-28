from functools import lru_cache
from pathlib import Path

import clickhouse_connect
from clickhouse_connect.driver.client import Client

from app.settings import get_settings

SCHEMA_PATH = Path(__file__).with_name("schema.sql")
TABLES = ("events", "facts", "case_events", "cards", "kb_revisions", "messages")

# Current value of every fact at time T; (ts, seq) keeps ties stable.
FACTS_AT_SQL = """
SELECT entity_id, attribute, argMax(value, (ts, seq)) AS value
FROM facts WHERE ts <= {t:DateTime64(3)} GROUP BY entity_id, attribute
"""


@lru_cache
def get_client() -> Client:
    s = get_settings()
    return clickhouse_connect.get_client(
        host=s.clickhouse_host,
        port=s.clickhouse_port,
        username=s.clickhouse_user,
        password=s.clickhouse_password.get_secret_value(),
        database=s.clickhouse_database,
        secure=s.clickhouse_secure,
    )


def schema_statements() -> list[str]:
    lines = [ln for ln in SCHEMA_PATH.read_text().splitlines() if not ln.lstrip().startswith("--")]
    return [stmt.strip() for stmt in "\n".join(lines).split(";") if stmt.strip()]


def apply_schema(client: Client) -> None:
    for statement in schema_statements():
        client.command(statement)


def ping() -> bool:
    return get_client().command("SELECT 1") == 1
