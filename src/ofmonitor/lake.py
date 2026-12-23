"""Acesso ao data lake. O mesmo código grava em disco local, MinIO ou AWS S3."""

import io
from datetime import date
from pathlib import Path
from typing import Protocol

import pandas as pd

from .config import Settings


class Lake(Protocol):
    def write(self, key: str, data: bytes) -> None: ...
    def read(self, key: str) -> bytes: ...
    def exists(self, key: str) -> bool: ...
    def list(self, prefix: str) -> list[str]: ...


class LocalLake:
    def __init__(self, root: str):
        self.root = Path(root)

    def write(self, key: str, data: bytes) -> None:
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        # Grava em arquivo temporário e renomeia: uma queda no meio não deixa arquivo pela metade
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)

    def read(self, key: str) -> bytes:
        return (self.root / key).read_bytes()

    def exists(self, key: str) -> bool:
        return (self.root / key).exists()

    def list(self, prefix: str) -> list[str]:
        base = self.root / prefix
        return sorted(str(p.relative_to(self.root)) for p in base.rglob("*") if p.is_file())


class S3Lake:
    def __init__(self, bucket: str, prefix: str = "", endpoint_url: str | None = None):
        import boto3

        self.bucket = bucket
        self.prefix = prefix.strip("/")
        self.client = boto3.client("s3", endpoint_url=endpoint_url or None)

    def ensure_bucket(self) -> None:
        """Cria o bucket só se ele não existir (útil no MinIO local).

        Usa head_bucket, que exige apenas s3:ListBucket. A AWS, com permissão mínima, nega
        list_buckets. Outro erro, como 403, sobe: o bucket existe, mas não é nosso.
        """
        from botocore.exceptions import ClientError

        try:
            self.client.head_bucket(Bucket=self.bucket)
        except ClientError as err:
            if err.response["Error"]["Code"] not in ("404", "NoSuchBucket"):
                raise
            self.client.create_bucket(Bucket=self.bucket)

    def _key(self, key: str) -> str:
        return f"{self.prefix}/{key}" if self.prefix else key

    def write(self, key: str, data: bytes) -> None:
        self.client.put_object(Bucket=self.bucket, Key=self._key(key), Body=data)

    def read(self, key: str) -> bytes:
        return self.client.get_object(Bucket=self.bucket, Key=self._key(key))["Body"].read()

    def exists(self, key: str) -> bool:
        full = self._key(key)
        page = self.client.list_objects_v2(Bucket=self.bucket, Prefix=full)
        return any(obj["Key"] == full for obj in page.get("Contents", []))

    def list(self, prefix: str) -> list[str]:
        cut = len(self.prefix) + 1 if self.prefix else 0
        pages = self.client.get_paginator("list_objects_v2").paginate(
            Bucket=self.bucket, Prefix=self._key(prefix)
        )
        return sorted(o["Key"][cut:] for page in pages for o in page.get("Contents", []))


def get_lake(settings: Settings) -> Lake:
    if settings.lake_uri.startswith("s3://"):
        bucket, _, prefix = settings.lake_uri.removeprefix("s3://").partition("/")
        return S3Lake(bucket, prefix, settings.s3_endpoint_url)
    return LocalLake(settings.lake_uri)


# ── Convenção de caminhos ────────────────────────────────────────────────────


def bronze_key(day: date, filename: str) -> str:
    return f"bronze/participants/ingestion_date={day:%Y-%m-%d}/{filename}"


def silver_key(table: str, day: date) -> str:
    return f"silver/{table}/snapshot_date={day:%Y-%m-%d}/part-0.parquet"


def write_parquet(lake: Lake, key: str, df: pd.DataFrame) -> None:
    buffer = io.BytesIO()
    df.to_parquet(buffer, index=False)
    lake.write(key, buffer.getvalue())


def read_parquet(lake: Lake, key: str) -> pd.DataFrame:
    return pd.read_parquet(io.BytesIO(lake.read(key)))
