import json
from datetime import date, timedelta

import boto3
import pandas as pd
import pytest
from moto import mock_aws

from ofmonitor.demo import make_days
from ofmonitor.ingest import ingest
from ofmonitor.lake import S3Lake, read_parquet, silver_key
from ofmonitor.quality import RULES_VERSION
from ofmonitor.silver import VolumeError, build_silver
from ofmonitor.warehouse import _rules_version

END = date(2026, 12, 20)


def save(lake, settings, tmp_path, day, payload):
    file = tmp_path / f"{day}.json"
    file.write_text(json.dumps(payload))
    ingest(lake, settings, day, file=file, source="demo")


def test_silver_is_typed_and_reproducible(lake, settings, tmp_path):
    day, payload = next(make_days(8, end=END))
    save(lake, settings, tmp_path, day, payload)
    build_silver(lake, settings, day)
    key = silver_key("api_resources", day)
    first = lake.read(key)
    df = read_parquet(lake, key)
    assert str(df["version_major"].dtype) == "Int64"
    assert isinstance(df["certification_expiration_date"].dropna().iloc[0], date)
    build_silver(lake, settings, day)
    assert lake.read(key) == first


def test_silver_records_rules_version(lake, settings, tmp_path):
    # Item 2.3: cada partição diz com qual versão das regras foi avaliada
    day, payload = next(make_days(8, end=END))
    save(lake, settings, tmp_path, day, payload)
    build_silver(lake, settings, day)
    results = read_parquet(lake, silver_key("rule_results", day))
    assert set(results["rules_version"]) == {RULES_VERSION}
    assert _rules_version(results) == RULES_VERSION


def test_rules_version_of_old_or_mixed_partition():
    # Prata anterior ao controle fica sem versão; versões misturadas não podem ser carregadas
    assert _rules_version(pd.DataFrame({"rule_id": ["INS-01"]})) is None
    with pytest.raises(ValueError, match="mais de uma versão"):
        _rules_version(pd.DataFrame({"rules_version": ["1", "2"]}))


def test_truncated_file_is_blocked_even_twice_in_a_row(lake, settings, tmp_path):
    day, payload = next(make_days(8, end=END))
    save(lake, settings, tmp_path, day, payload)
    build_silver(lake, settings, day)
    for offset in (1, 2):
        bad_day = day + timedelta(days=offset)
        save(lake, settings, tmp_path, bad_day, payload[:10])
        with pytest.raises(VolumeError):
            build_silver(lake, settings, bad_day)
        assert not lake.exists(silver_key("institutions", bad_day))
    build_silver(lake, settings, bad_day, allow_drop=True)


@mock_aws
def test_s3_lake(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "teste")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "teste")
    lake = S3Lake("lake", "dev")
    lake.ensure_bucket()
    lake.ensure_bucket()
    lake.write("bronze/a.json", b"1")
    assert lake.read("bronze/a.json") == b"1"
    assert lake.exists("bronze/a.json") and not lake.exists("bronze/a")
    assert lake.list("bronze/") == ["bronze/a.json"]
    keys = [o["Key"] for o in boto3.client("s3").list_objects_v2(Bucket="lake")["Contents"]]
    assert keys == ["dev/bronze/a.json"]


def test_ensure_bucket_nao_mascara_acesso_negado():
    """403 no head_bucket significa bucket de outra conta: deve falhar, e não tentar criar."""
    from botocore.exceptions import ClientError

    class Client:
        def head_bucket(self, Bucket):
            raise ClientError({"Error": {"Code": "403"}}, "HeadBucket")

        def create_bucket(self, Bucket):
            raise AssertionError("não deveria criar")

    lake = S3Lake.__new__(S3Lake)
    lake.bucket, lake.client = "alheio", Client()
    with pytest.raises(ClientError):
        lake.ensure_bucket()
