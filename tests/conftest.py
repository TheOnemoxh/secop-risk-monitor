from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest

from secop.config import Settings, get_settings

FIXTURES = Path(__file__).parent / "fixtures" / "secop"
TEST_DB = os.environ.get("TEST_DATABASE_URL", "postgresql://secop:secop@localhost:5432/secop_test")


def _db_available() -> bool:
    try:
        with psycopg.connect(TEST_DB, connect_timeout=2):
            return True
    except psycopg.OperationalError:
        return False


DB_AVAILABLE = _db_available()


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if DB_AVAILABLE:
        return
    skip = pytest.mark.skip(reason=f"PostgreSQL not reachable at {TEST_DB}")
    for item in items:
        if "postgres" in item.keywords or "dbt" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(autouse=True)
def _fresh_settings() -> Iterator[None]:
    """Never let one test's SECOP_* environment leak into the next."""
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        database_url=TEST_DB,
        data_dir=tmp_path / "data",
        export_dir=tmp_path / "export",
        page_size=1000,
        max_retries=2,
    )


@pytest.fixture
def db() -> Iterator[psycopg.Connection[Any]]:
    """A connection to an emptied test database."""
    with psycopg.connect(TEST_DB, autocommit=True) as conn:
        conn.execute("DROP SCHEMA IF EXISTS raw, meta, ml CASCADE")
    with psycopg.connect(TEST_DB) as conn:
        yield conn
