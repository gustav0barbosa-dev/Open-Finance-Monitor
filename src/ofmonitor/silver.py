"""Prata: bronze → tabelas planas, tipadas e validadas, em Parquet."""

import logging
from datetime import date

import pandas as pd

from .config import Settings
from .flatten import TABLES, flatten, parse_br_date
from .ingest import previous_manifest, read_bronze, read_manifest
from .lake import Lake, silver_key, write_parquet
from .quality import RULES_VERSION, evaluate

log = logging.getLogger(__name__)

QUALITY_COLUMNS = {
    "quarantine": ["source_table", "record_index", "record_key", "organisation_id", "rule_ids",
                   "payload"],
    "issues": ["rule_id", "source_table", "record_key", "organisation_id", "severity",
               "observed_value"],
    "rule_results": ["organisation_id", "rule_id", "evaluated", "failed", "rules_version"],
}  # fmt: skip


class VolumeError(RuntimeError):
    """O arquivo encolheu demais: mais provável ser falha da fonte do que saída em massa."""


def check_volume(current: dict, previous: dict | None, max_drop: float) -> None:
    if not previous:
        return
    drop = 1 - current["organisations"] / previous["organisations"]
    if drop > max_drop:
        raise VolumeError(
            f"instituições caíram {drop:.0%} ({previous['organisations']} em "
            f"{previous['snapshot_date']} → {current['organisations']}); limite {max_drop:.0%}"
        )


def _typed(table: str, rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=TABLES[table])
    if "created_at" in df:
        df["created_at"] = pd.to_datetime(df["created_at"], errors="coerce", utc=True)
    if table == "api_resources":
        for column in ("certification_start_date", "certification_expiration_date"):
            parsed = [parse_br_date(v) for v in df[column]]
            df[column] = pd.Series([d.date() if d else None for d in parsed], dtype="object")
        parts = df["api_version"].astype("string").str.extract(r"^(\d+)\.(\d+)\.(\d+)")
        for i, name in enumerate(("version_major", "version_minor", "version_patch")):
            df[name] = parts[i].astype("Int64")
    return df


def build_silver(lake: Lake, settings: Settings, day: date, allow_drop: bool = False) -> dict:
    if not allow_drop:
        check_volume(
            read_manifest(lake, day), previous_manifest(lake, day), settings.max_volume_drop
        )

    tables = flatten(read_bronze(lake, day))
    report = evaluate(tables, day)

    frames = {name: _typed(name, rows) for name, rows in report.valid.items()}
    for name, columns in QUALITY_COLUMNS.items():
        frames[name] = pd.DataFrame(getattr(report, {"rule_results": "results"}.get(name, name)),
                                    columns=columns)  # fmt: skip
    # A versão viaja com a partição: quem carrega a prata não pode supor qual código a gerou
    frames["rule_results"]["rules_version"] = RULES_VERSION
    for name, df in frames.items():
        df.insert(0, "snapshot_date", day)
        write_parquet(lake, silver_key(name, day), df)

    summary = {
        "rows_in": sum(len(rows) for rows in tables.values()),
        "rows_out": sum(len(rows) for rows in report.valid.values()),
        "rows_quarantined": len(report.quarantine),
    }
    log.info(
        "prata gravada",
        extra={
            "snapshot_date": day,
            "issues": len(report.issues),
            "rules_version": RULES_VERSION,
            **summary,
        },
    )
    return summary
