"""Carga da prata no PostgreSQL, uma partição diária por transação."""

import logging
from datetime import date
from importlib.resources import files

import pandas as pd
import psycopg
from psycopg import sql

from .config import Settings
from .ingest import read_manifest
from .lake import Lake, read_parquet, silver_key
from .quality import RULES

log = logging.getLogger(__name__)

# Ordem de carga: silver.snapshots vem antes por causa das chaves estrangeiras
PARTITIONED = [
    ("silver", "institutions"),
    ("silver", "authorisation_servers"),
    ("silver", "api_resources"),
    ("silver", "api_endpoints"),
    ("quality", "rule_results"),
    ("quality", "issues"),
    ("quality", "quarantine"),
]


class SourceMixError(RuntimeError):
    """Dados reais e de demonstração não podem dividir o mesmo banco."""


def connect(settings: Settings) -> psycopg.Connection:
    return psycopg.connect(**settings.pg_dsn)


def init_db(settings: Settings) -> None:
    with connect(settings) as conn:
        conn.execute(files("ofmonitor").joinpath("ddl.sql").read_text(encoding="utf-8"))
        with conn.cursor() as cur:
            cur.executemany(
                """INSERT INTO quality.rules VALUES (%s, %s, %s, %s, %s, %s)
                   ON CONFLICT (rule_id) DO UPDATE SET
                     source_table = excluded.source_table, dimension = excluded.dimension,
                     severity = excluded.severity, weight = excluded.weight,
                     description = excluded.description""",
                [(r.id, r.table, r.dimension, r.severity, r.weight, r.description) for r in RULES],
            )


def _copy(cur: psycopg.Cursor, schema: str, table: str, df: pd.DataFrame) -> None:
    statement = sql.SQL("COPY {} ({}) FROM STDIN").format(
        sql.Identifier(schema, table), sql.SQL(", ").join(map(sql.Identifier, df.columns))
    )
    clean = df.astype(object).where(df.notna(), None)
    with cur.copy(statement) as copy:
        for row in clean.itertuples(index=False, name=None):
            copy.write_row(row)


def _rules_version(rule_results: pd.DataFrame) -> str | None:
    """Versão das regras da partição; None se a prata é anterior ao controle de versão."""
    if "rules_version" not in rule_results:
        return None
    versions = set(rule_results["rules_version"].dropna())
    if len(versions) > 1:
        raise ValueError(f"partição com mais de uma versão das regras: {sorted(versions)}")
    return versions.pop() if versions else None


def load(lake: Lake, settings: Settings, day: date) -> dict:
    """Substitui a partição do dia. Rodar de novo produz o mesmo resultado."""
    init_db(settings)
    manifest = read_manifest(lake, day)
    rows = 0
    with connect(settings) as conn, conn.cursor() as cur:
        cur.execute("SELECT DISTINCT source FROM silver.snapshots")
        others = {r[0] for r in cur.fetchall()} - {manifest["source"]}
        if others:
            raise SourceMixError(
                f"o banco já tem dados de {sorted(others)} e esta carga é de "
                f"'{manifest['source']}'; use outro POSTGRES_DB"
            )
        for schema, table in reversed(PARTITIONED):
            cur.execute(
                sql.SQL("DELETE FROM {} WHERE snapshot_date = %s").format(
                    sql.Identifier(schema, table)
                ),
                [day],
            )
        cur.execute(
            """INSERT INTO silver.snapshots
                 (snapshot_date, collected_at, source, origin, sha256, bytes, organisations)
               VALUES (%(snapshot_date)s, %(collected_at)s, %(source)s, %(origin)s, %(sha256)s,
                       %(bytes)s, %(organisations)s)
               ON CONFLICT (snapshot_date) DO UPDATE SET
                 collected_at = excluded.collected_at, origin = excluded.origin,
                 sha256 = excluded.sha256, bytes = excluded.bytes,
                 organisations = excluded.organisations""",
            manifest,
        )
        for schema, table in PARTITIONED:
            df = read_parquet(lake, silver_key(table, day))
            _copy(cur, schema, table, df)
            rows += len(df)
            if table == "rule_results":
                version = _rules_version(df)
        # A versão vem da prata, não do código que carrega: assim o banco diz a verdade
        cur.execute(
            "UPDATE silver.snapshots SET rules_version = %s WHERE snapshot_date = %s",
            [version, day],
        )
    log.info(
        "carga concluída", extra={"snapshot_date": day, "rows_out": rows, "rules_version": version}
    )
    return {"rows_in": rows, "rows_out": rows}
