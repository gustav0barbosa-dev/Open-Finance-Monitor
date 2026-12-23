"""Configuração lida de variáveis de ambiente (ver .env.example)."""

import os
from dataclasses import dataclass, field
from datetime import date, datetime
from zoneinfo import ZoneInfo

TIMEZONE = ZoneInfo("America/Sao_Paulo")
DIRECTORY_URL = "https://data.directory.openbankingbrasil.org.br/participants"


def _env(name: str, default: str):
    return field(default_factory=lambda: os.getenv(name) or default)


def _env_float(name: str, default: float):
    return field(default_factory=lambda: float(os.getenv(name) or default))


@dataclass(frozen=True)
class Settings:
    directory_url: str = _env("DIRECTORY_URL", DIRECTORY_URL)
    http_timeout_s: float = _env_float("HTTP_TIMEOUT_S", 60)
    http_attempts: float = _env_float("HTTP_ATTEMPTS", 4)

    # "s3://bucket/prefixo" (MinIO ou AWS) ou um caminho local
    lake_uri: str = _env("LAKE_URI", "data/lake")
    s3_endpoint_url: str = _env("S3_ENDPOINT_URL", "")

    pg_host: str = _env("POSTGRES_HOST", "localhost")
    pg_port: str = _env("POSTGRES_PORT", "5432")
    pg_db: str = _env("POSTGRES_DB", "ofmonitor")
    pg_user: str = _env("POSTGRES_USER", "ofmonitor")
    pg_password: str = _env("POSTGRES_PASSWORD", "ofmonitor")

    dbt_dir: str = _env("DBT_DIR", "dbt")
    dbt_bin: str = _env("DBT_BIN", "dbt")

    # Limites dos alertas
    max_volume_drop: float = _env_float("MAX_VOLUME_DROP", 0.20)
    max_quarantine_rate: float = _env_float("MAX_QUARANTINE_RATE", 0.05)
    max_duration_ratio: float = _env_float("MAX_DURATION_RATIO", 3.0)
    alert_webhook_url: str = _env("ALERT_WEBHOOK_URL", "")

    @property
    def pg_dsn(self) -> dict:
        return {
            "host": self.pg_host,
            "port": self.pg_port,
            "dbname": self.pg_db,
            "user": self.pg_user,
            "password": self.pg_password,
            "connect_timeout": 10,
        }


def today() -> date:
    return datetime.now(TIMEZONE).date()
