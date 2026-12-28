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
docker compose run --rm --no-deps -w /app dashboard ofm init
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

Para voltar a ter o make, rode winget install GnuWin32.Make. Depois reabra o terminal. O make up e o make run do README passam a funcionar como estão.

O login é MINIO_ROOT_USER e MINIO_ROOT_PASSWORD, do seu .env.

Para ver o painel com histórico sem esperar vários dias, use `make demo` no lugar de `make run`.
Os dados são fictícios. Antes de passar para os reais, rode `make reset`, que **apaga** o banco e o lake.

### Usar a AWS S3 no lugar do MinIO

No `.env`, defina `LAKE_URI=s3://seu-bucket`, `AWS_DEFAULT_REGION`, `AWS_ACCESS_KEY_ID` e
`AWS_SECRET_ACCESS_KEY`, e deixe `S3_ENDPOINT_URL=` presente e vazio. Sem essas variáveis, o Compose
usa o MinIO local. O usuário IAM precisa só de `s3:ListBucket` e `s3:GetBucketLocation` no bucket e de
`s3:GetObject` e `s3:PutObject` nos objetos. Para copiar o bronze já coletado, veja o diário do ESCOPO.

### Coleta diária na nuvem (GitHub Actions)

O workflow `.github/workflows/ingest.yml` roda `ofm ingest` todo dia às 6h17 (Brasília), sem depender do
seu computador. Configure uma vez no GitHub, em Settings:

1. **Environments** > novo ambiente `coleta`, com *Deployment branches* restrito a `main`.
2. No ambiente, crie os **secrets** `AWS_ACCESS_KEY_ID` e `AWS_SECRET_ACCESS_KEY` (usuário IAM de
   permissão mínima) e as **variables** `LAKE_BUCKET` (só o nome do bucket) e `AWS_REGION`.
3. Em Actions > *Coleta diária* > *Run workflow*, faça um disparo de teste.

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
- [Consultas de análise e resultados conferidos](analysis/README.md)
- Linhagem do dbt: `make docs`

## Limitações

- O histórico começa na primeira coleta; a fonte não publica o passado.
- "Versão antiga" é uma referência observada nos dados, e não o calendário regulatório.
- O diretório mostra o que foi **cadastrado**, e não se a API está respondendo.
