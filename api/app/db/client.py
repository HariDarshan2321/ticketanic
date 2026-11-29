"""ClickHouse connection, schema bootstrap and the point-in-time facts query."""

from functools import lru_cache
from pathlib import Path

import clickhouse_connect
from clickhouse_connect.driver.client import Client

from app.settings import Settings, get_settings

SCHEMA_PATH = Path(__file__).with_name("schema.sql")
TABLES = ("events", "facts", "case_events", "cards", "kb_revisions", "messages")
# Own seq space (epoch ms); kept out of TABLES so it never feeds the global sequence.
SIDE_TABLES = ("assistant_memory",)

# Current value of every fact at time T; (ts, seq) keeps ties stable.
FACTS_AT_SQL = """
SELECT entity_id, attribute, argMax(value, (ts, seq)) AS value
FROM facts WHERE ts <= {t:DateTime64(3)} GROUP BY entity_id, attribute
"""


def connect(
    s: Settings, database: str | None = None, *, connect_timeout: int = 10, timeout: int = 60
) -> Client:
    return clickhouse_connect.get_client(
        host=s.clickhouse_host,
        port=s.clickhouse_port,
        username=s.clickhouse_user,
        password=s.clickhouse_password.get_secret_value(),
        database=database or s.clickhouse_database,
        secure=s.clickhouse_secure,
        # Sync routes run in a thread pool; a shared session id would hit SESSION_IS_LOCKED.
        autogenerate_session_id=False,
        connect_timeout=connect_timeout,
        send_receive_timeout=timeout,
    )


def ensure_database(s: Settings) -> None:
    # The target database may not exist yet, so connect to `default` to create it.
    admin = connect(s, database="default")
    admin.command(f"CREATE DATABASE IF NOT EXISTS `{s.clickhouse_database}`")


@lru_cache
def get_client() -> Client:
    s = get_settings()
    ensure_database(s)
    client = connect(s)
    apply_schema(client)
    return client


def schema_statements() -> list[str]:
    lines = [ln for ln in SCHEMA_PATH.read_text().splitlines() if not ln.lstrip().startswith("--")]
    return [stmt.strip() for stmt in "\n".join(lines).split(";") if stmt.strip()]


def apply_schema(client: Client) -> None:
    for statement in schema_statements():
        client.command(statement)


def ping() -> bool:
    return get_client().command("SELECT 1") == 1
