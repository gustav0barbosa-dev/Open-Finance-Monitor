# Imagem da linha de comando (ofm) e do dashboard
FROM python:3.12-slim

RUN useradd --create-home app && mkdir /app && chown app /app
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir ".[dbt,dashboard]"
COPY --chown=app dbt ./dbt
COPY --chown=app dashboard ./dashboard
USER app
WORKDIR /app/dashboard
ENV DBT_DIR=/app/dbt
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.headless=true"]
