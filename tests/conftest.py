import os

import psycopg
import pytest

from ofmonitor.config import Settings
from ofmonitor.lake import LocalLake


@pytest.fixture
def lake(tmp_path):
    return LocalLake(str(tmp_path / "lake"))


@pytest.fixture
def settings(tmp_path):
    return Settings(lake_uri=str(tmp_path / "lake"), directory_url="https://dir.example/p")


@pytest.fixture
def db_settings(tmp_path, monkeypatch):
    """Banco descartável. Só roda se OFM_TEST_DB existir, porque APAGA os schemas dele."""
    name = os.getenv("OFM_TEST_DB")
    if not name:
        pytest.skip("defina OFM_TEST_DB com o nome de um banco descartável")
    monkeypatch.setenv("POSTGRES_DB", name)
    settings = Settings(lake_uri=str(tmp_path / "lake"))
    with psycopg.connect(**settings.pg_dsn) as conn:
        for schema in ("silver", "quality", "monitoring", "staging", "history", "gold"):
            conn.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
    return settings
