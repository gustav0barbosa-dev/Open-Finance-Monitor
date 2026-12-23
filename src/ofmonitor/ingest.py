"""Bronze: baixa o diretório de participantes e guarda exatamente o que chegou."""

import gzip
import hashlib
import json
import logging
from datetime import date, datetime
from pathlib import Path

import httpx
from tenacity import (
    Retrying,
    before_sleep_log,
    retry_if_exception,
    stop_after_attempt,
    wait_random_exponential,
)

from .config import TIMEZONE, Settings, today
from .lake import Lake, bronze_key

log = logging.getLogger(__name__)
USER_AGENT = "open-finance-monitor/0.1 (projeto academico; 1 coleta por dia)"


class IngestError(RuntimeError):
    """A coleta não produziu um arquivo utilizável."""


def _is_transient(exc: BaseException) -> bool:
    """Só repete o que pode se resolver sozinho. Um 404 não melhora com insistência."""
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code == 429 or exc.response.status_code >= 500
    return isinstance(exc, httpx.TransportError)


def download(settings: Settings, wait=None) -> bytes:
    retrying = Retrying(
        retry=retry_if_exception(_is_transient),
        stop=stop_after_attempt(int(settings.http_attempts)),
        wait=wait or wait_random_exponential(multiplier=2, max=60),
        before_sleep=before_sleep_log(log, logging.WARNING),
        reraise=True,
    )
    for attempt in retrying:
        with attempt:
            response = httpx.get(
                settings.directory_url,
                timeout=settings.http_timeout_s,
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                follow_redirects=True,
            )
            response.raise_for_status()
            return response.content
    raise AssertionError("inalcançável")


def _parse(raw: bytes) -> list[dict]:
    try:
        payload = json.loads(raw)
    except ValueError as exc:
        raise IngestError("a resposta não é um JSON válido") from exc
    if not isinstance(payload, list) or not payload:
        raise IngestError("esperava uma lista não vazia de instituições")
    return payload


def ingest(
    lake: Lake,
    settings: Settings,
    day: date,
    file: Path | None = None,
    source: str = "directory",
    force: bool = False,
) -> dict:
    """Grava o JSON bruto e um manifesto. Repetir no mesmo dia não baixa de novo."""
    manifest_key = bronze_key(day, "manifest.json")
    if lake.exists(manifest_key) and not force:
        log.info("bronze já existe, coleta ignorada", extra={"snapshot_date": day})
        return read_manifest(lake, day)

    if file:
        raw, origin = file.read_bytes(), str(file)
        collected_at = datetime(day.year, day.month, day.day, 12, tzinfo=TIMEZONE)
    elif day == today():
        raw, origin = download(settings), settings.directory_url
        collected_at = datetime.now(TIMEZONE)
    else:
        # A fonte só publica o estado de agora. Aceitar outra data gravaria um histórico falso.
        raise IngestError(f"não há bronze de {day} e a fonte só fornece o estado de hoje")

    payload = _parse(raw)
    manifest = {
        "snapshot_date": day.isoformat(),
        "collected_at": collected_at.isoformat(),
        "source": source,
        "origin": origin,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "bytes": len(raw),
        "organisations": len(payload),
    }
    lake.write(bronze_key(day, "participants.json.gz"), gzip.compress(raw, mtime=0))
    # O manifesto é gravado por último: se ele existe, a coleta terminou.
    lake.write(manifest_key, json.dumps(manifest, ensure_ascii=False, indent=2).encode())
    log.info("bronze gravado", extra=manifest)
    return manifest


def read_manifest(lake: Lake, day: date) -> dict:
    return json.loads(lake.read(bronze_key(day, "manifest.json")))


def read_bronze(lake: Lake, day: date) -> list[dict]:
    return _parse(gzip.decompress(lake.read(bronze_key(day, "participants.json.gz"))))


def previous_manifest(lake: Lake, day: date) -> dict | None:
    """Manifesto do último dia anterior que chegou à prata.

    Dias barrados não contam: senão um arquivo truncado viraria a nova referência
    e o truncado do dia seguinte passaria.
    """
    days = {
        key.split("snapshot_date=")[1][:10]
        for key in lake.list("silver/institutions/")
        if key.endswith(".parquet")
    }
    earlier = sorted(d for d in days if d < day.isoformat())
    return read_manifest(lake, date.fromisoformat(earlier[-1])) if earlier else None
