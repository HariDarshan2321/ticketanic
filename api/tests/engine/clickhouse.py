"""ClickHouse + data-pack fixtures shared by the engine test folders.

Tests run against a real ClickHouse (TEST_CLICKHOUSE_URL, default http://localhost:8123) in a
throwaway database. Without a server or the data pack they skip, unless REQUIRE_TEST_DEPS=1 (CI).
"""

import os
import uuid
from collections.abc import Iterator
from urllib.parse import urlparse

import clickhouse_connect
import pytest

from app.db.client import apply_schema
from app.engine.store import Store
from app.loader.load import load
from app.loader.pack import Pack, read_pack
from app.settings import get_settings


def _missing(reason: str) -> None:
    if os.environ.get("REQUIRE_TEST_DEPS") == "1":
        pytest.fail(reason)
    pytest.skip(reason)


def _connect(database: str = "default"):
    url = urlparse(os.environ.get("TEST_CLICKHOUSE_URL", "http://localhost:8123"))
    return clickhouse_connect.get_client(
        host=url.hostname or "localhost",
        port=url.port or 8123,
        username=url.username or "default",
        password=url.password or "",
        database=database,
        secure=url.scheme == "https",
        autogenerate_session_id=False,
        connect_timeout=3,
    )


@pytest.fixture(scope="session")
def pack() -> Pack:
    data_dir = get_settings().data_dir
    if not (data_dir / "_meta.json").exists():
        _missing(f"data pack not found at {data_dir}; run `make fetch-data`")
    return read_pack(data_dir)


@pytest.fixture(scope="session")
def ch_admin():
    try:
        client = _connect()
        client.command("SELECT 1")
    except Exception as exc:
        _missing(f"ClickHouse not reachable: {exc}")
    return client


def _fresh_store(ch_admin, pack: Pack) -> Iterator[Store]:
    name = f"ticketanic_test_{uuid.uuid4().hex[:10]}"
    ch_admin.command(f"CREATE DATABASE {name}")
    try:
        client = _connect(name)
        apply_schema(client)
        store = Store(client)
        load(store, pack.data_dir)
        yield store
    finally:
        ch_admin.command(f"DROP DATABASE IF EXISTS {name}")


@pytest.fixture(scope="session")
def loaded_store(ch_admin, pack) -> Iterator[Store]:
    """Read-only: the data pack loaded once per session. Do not write to it."""
    yield from _fresh_store(ch_admin, pack)


@pytest.fixture
def store(ch_admin, pack) -> Iterator[Store]:
    """A freshly loaded database per test, safe to write to."""
    yield from _fresh_store(ch_admin, pack)
