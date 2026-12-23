"""Coleta diária do diretório de participantes do Open Finance Brasil."""

from datetime import timedelta

import pendulum
from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

# O dia da coleta é o de São Paulo. Em UTC, uma execução às 22h cairia no dia seguinte.
DAY = (
    "{{ (dag_run.logical_date or dag_run.run_after)"
    ".astimezone(macros.dateutil.tz.gettz('America/Sao_Paulo')).strftime('%Y-%m-%d') }}"
)


def stage(name: str, **kwargs) -> BashOperator:
    return BashOperator(
        task_id=name,
        bash_command=f"/opt/ofm/bin/ofm {name} --date {DAY}",
        env={"OFM_RUN_ID": "{{ run_id }}"},
        append_env=True,
        **kwargs,
    )


with DAG(
    dag_id="open_finance_monitor",
    description="Diretório de participantes: bronze → prata → PostgreSQL → ouro → alertas",
    schedule="17 6 * * *",
    start_date=pendulum.datetime(2026, 12, 1, tz="America/Sao_Paulo"),
    catchup=False,  # a fonte só publica o estado atual; não existe passado para buscar
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=5)},
    tags=["open-finance"],
):
    init = BashOperator(task_id="init", bash_command="/opt/ofm/bin/ofm init")
    ingest, silver, load = stage("ingest"), stage("silver"), stage("load")
    gold = stage("gold", execution_timeout=timedelta(minutes=30))
    # Roda mesmo se algo falhou: é justamente quando o alerta importa
    alerts = stage("alerts", trigger_rule="all_done", retries=0)

    init >> ingest >> silver >> load >> gold >> alerts
