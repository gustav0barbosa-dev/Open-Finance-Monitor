"""Registro de cada etapa executada e regras de alerta."""

import logging
import os
import statistics
import time
import uuid
from contextlib import contextmanager
from datetime import UTC, date, datetime

import httpx
import psycopg

from .config import Settings
from .warehouse import connect

log = logging.getLogger(__name__)
METRICS = ("rows_in", "rows_out", "rows_quarantined")


def new_run_id() -> str:
    # Num DAG as etapas são processos separados; OFM_RUN_ID as reúne na mesma execução
    return os.getenv("OFM_RUN_ID") or uuid.uuid4().hex


@contextmanager
def track(settings: Settings, stage: str, day: date, run_id: str):
    """Mede a etapa e grava em monitoring.pipeline_runs, com sucesso ou falha."""
    metrics: dict = {}
    started_at, start = datetime.now(UTC), time.perf_counter()
    status, error = "SUCCESS", None
    try:
        yield metrics
    except BaseException as exc:
        status, error = "FAILED", f"{type(exc).__name__}: {exc}"[:2000]
        raise
    finally:
        event = {
            "run_id": run_id, "stage": stage, "snapshot_date": day, "status": status,
            "started_at": started_at, "duration_ms": round((time.perf_counter() - start) * 1000),
            "error": error, **{m: metrics.get(m) for m in METRICS},
        }  # fmt: skip
        log.log(logging.INFO if status == "SUCCESS" else logging.ERROR, "etapa encerrada",
                extra=event)  # fmt: skip
        _save(settings, event)


def _save(settings: Settings, event: dict) -> None:
    """Se o banco estiver fora do ar, a métrica fica só no log e a coleta não se perde."""
    columns = ", ".join(event)
    values = ", ".join(f"%({name})s" for name in event)
    try:
        with connect(settings) as conn:
            conn.execute(
                f"INSERT INTO monitoring.pipeline_runs ({columns}) VALUES ({values})", event
            )
    except psycopg.Error as exc:
        log.warning("métrica não gravada no banco", extra={"error": str(exc).strip()})


def find_alerts(settings: Settings, conn: psycopg.Connection, day: date) -> list[dict]:
    alerts = []

    # Última tentativa de cada etapa: uma falha já resolvida por retry não vira alerta
    latest = conn.execute(
        """SELECT DISTINCT ON (stage) stage, status, error, duration_ms, rows_in, rows_quarantined
           FROM monitoring.pipeline_runs WHERE snapshot_date = %s
           ORDER BY stage, started_at DESC""",
        [day],
    ).fetchall()
    for stage, status, error, duration, rows_in, quarantined in latest:
        if status == "FAILED":
            alerts.append(("STAGE_FAILED_" + stage.upper(), "CRITICAL", f"{stage}: {error}"))
            continue
        if rows_in and quarantined and quarantined / rows_in > settings.max_quarantine_rate:
            alerts.append((
                "HIGH_QUARANTINE", "WARNING",
                f"{quarantined} de {rows_in} registros em quarentena ({quarantined / rows_in:.1%})",
            ))  # fmt: skip
        history = [
            r[0]
            for r in conn.execute(
                """SELECT duration_ms FROM monitoring.pipeline_runs
                   WHERE stage = %s AND status = 'SUCCESS' AND snapshot_date < %s
                   ORDER BY started_at DESC LIMIT 14""",
                [stage, day],
            )
        ]
        # Menos de 5 execuções não formam uma referência; menos de 10 s não preocupa ninguém
        if len(history) >= 5 and duration > 10_000:
            typical = statistics.median(history)
            if duration > settings.max_duration_ratio * typical:
                alerts.append((
                    "SLOW_" + stage.upper(), "WARNING",
                    f"{stage} levou {duration / 1000:.0f} s; o normal é {typical / 1000:.0f} s",
                ))  # fmt: skip

    loaded = conn.execute(
        "SELECT 1 FROM silver.snapshots WHERE snapshot_date = %s", [day]
    ).fetchone()
    if not loaded:
        alerts.append(("NO_SNAPSHOT", "CRITICAL", f"nenhum dado carregado para {day}"))

    return [dict(zip(("code", "severity", "message"), a, strict=True)) for a in alerts]


def run_alerts(settings: Settings, day: date) -> list[dict]:
    with connect(settings) as conn:
        alerts = find_alerts(settings, conn, day)
        conn.execute("DELETE FROM monitoring.alerts WHERE snapshot_date = %s", [day])
        for alert in alerts:
            conn.execute(
                """INSERT INTO monitoring.alerts (snapshot_date, code, severity, message)
                   VALUES (%s, %s, %s, %s)""",
                [day, alert["code"], alert["severity"], alert["message"]],
            )
            log.warning(
                "alerta",
                extra={
                    "snapshot_date": day,
                    "code": alert["code"],
                    "severity": alert["severity"],
                    "detail": alert["message"],  # "message" é um nome reservado do logging
                },
            )

    if alerts and settings.alert_webhook_url:
        lines = "\n".join(f"[{a['severity']}] {a['message']}" for a in alerts)
        body = {"text": f"Open Finance Monitor, {day}\n{lines}"}
        try:
            httpx.post(settings.alert_webhook_url, json=body, timeout=10).raise_for_status()
        except httpx.HTTPError as exc:
            log.error("webhook de alerta falhou", extra={"error": type(exc).__name__})
    return alerts
