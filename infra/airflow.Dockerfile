FROM apache/airflow:3.1.3-python3.12

USER root
RUN mkdir -p /opt/ofm /opt/project /opt/airflow/state && chown airflow:0 /opt/ofm /opt/project /opt/airflow/state
USER airflow

# O projeto fica em um venv próprio: dbt e Airflow exigem versões conflitantes de bibliotecas
COPY --chown=airflow:0 pyproject.toml README.md /opt/project/
COPY --chown=airflow:0 src /opt/project/src
RUN python -m venv /opt/ofm && /opt/ofm/bin/pip install --no-cache-dir "/opt/project[dbt]"

COPY --chown=airflow:0 dbt /opt/project/dbt
COPY airflow/dags /opt/airflow/dags
ENV DBT_DIR=/opt/project/dbt DBT_BIN=/opt/ofm/bin/dbt
