# Open Finance Monitor

Pipeline que coleta todo dia o [diretório público de participantes](https://data.directory.openbankingbrasil.org.br/participants)
do Open Finance Brasil, guarda o histórico, mede a qualidade dos cadastros e mostra o que mudou.

> Projeto acadêmico independente, sem vínculo com a Associação Open Finance Brasil ou o Banco Central.

![Painel com dados fictícios de demonstração](docs/dashboard.png)

*Imagem com dados fictícios de demonstração.*

## Arquitetura

```mermaid
flowchart LR
    API[Diretório público] -->|retry e timeout| B[(Bronze<br/>JSON por data)]
    B --> Q{19 regras de<br/>qualidade}
    Q -->|válidos| S[(Prata<br/>Parquet)]
    Q -->|inválidos| X[(Quarentena)]
    S --> PG[(PostgreSQL)]
    X --> PG
    PG --> D[dbt<br/>ouro e snapshots]
    D --> DB[Dashboard]
    M[Monitoramento<br/>e alertas] -.-> DB
```

Python 3.11+, PostgreSQL 16, dbt, Airflow 3, MinIO/S3, Streamlit, Docker e GitHub Actions.

## Como rodar

Requisitos: Docker com Compose e Make. No Windows, use o WSL2.

```bash
cp .env.example .env      # troque as senhas
make up
make run                  # coleta e processa os dados reais de hoje
```

| Serviço | Endereço |
|---|---|
| Dashboard | http://localhost:8501 |
| Airflow | http://localhost:8080 |
| MinIO | http://localhost:9001 |

No Airflow, ative a DAG `open_finance_monitor` para coletar todo dia às 6h17.

Para ver o painel com histórico sem esperar vários dias, use `make demo` no lugar de `make run`.
Os dados são fictícios. Antes de passar para os reais, rode `make reset`, que **apaga** o banco e o lake.

### Etapas separadas

```bash
ofm ingest | silver | load | gold | alerts   # ou "ofm run" para todas
ofm silver --date 2027-01-10                 # reprocessa um dia já coletado
```

## Testes

```bash
pip install -e ".[dev,dbt]"
make test                                    # não precisa de banco
OFM_TEST_DB=ofm_test pytest                  # completo; APAGA os schemas do banco ofm_test
```

O teste completo processa 8 dias com mudanças e defeitos plantados e confere se o pipeline encontrou
exatamente esses.

## Documentação

- [Escopo e próximas fases](docs/ESCOPO.md)
- [Dicionário de dados e regras](docs/DICIONARIO.md)
- [Decisões técnicas](docs/DECISOES.md)
- [Dados pessoais e uso responsável](docs/LGPD.md)
- Linhagem do dbt: `make docs`

## Limitações

- O histórico começa na primeira coleta; a fonte não publica o passado.
- "Versão antiga" é uma referência observada nos dados, e não o calendário regulatório.
- O diretório mostra o que foi **cadastrado**, e não se a API está respondendo.
