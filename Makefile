.PHONY: help up down demo run test lint docs reset
OFM = docker compose run --rm --no-deps -w /app dashboard ofm

help:
	@echo "make up     sobe Postgres, MinIO, Airflow e dashboard"
	@echo "make demo   carrega 14 dias FICTICIOS no banco (use um banco vazio)"
	@echo "make run    coleta e processa o diretorio real de hoje"
	@echo "make test   roda os testes que nao precisam de banco"
	@echo "make lint   confere estilo"
	@echo "make docs   abre a linhagem do dbt em http://localhost:8081"
	@echo "make reset  APAGA os volumes do projeto (banco e lake)"

up:
	docker compose up -d --build

down:
	docker compose down

demo:
	docker compose run --rm --no-deps -w /app dashboard sh -c '\
	  ofm init && ofm demo-data --days 14 --out /tmp/demo && \
	  for f in /tmp/demo/*.json; do \
	    ofm run --date $$(basename $$f .json) --file $$f --source demo || exit 1; \
	  done'

run:
	$(OFM) init
	$(OFM) run

test:
	pytest -m "not integration"

lint:
	ruff check . && ruff format --check .

reset:
	docker compose down -v

docs:
	docker compose run --rm -p 127.0.0.1:8081:8081 -w /app/dbt dashboard sh -c '\
	  dbt docs generate --profiles-dir . && dbt docs serve --profiles-dir . --host 0.0.0.0 --port 8081 --no-browser'
