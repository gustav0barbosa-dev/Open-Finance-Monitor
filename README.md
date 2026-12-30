# Open Finance Monitor

Pipeline de dados que coleta todo dia o [diretório público de participantes](https://data.directory.openbankingbrasil.org.br/participants)
do Open Finance Brasil, guarda o histórico, mede a qualidade dos cadastros e mostra o que mudou.

> Projeto acadêmico independente, sem vínculo com a Associação Open Finance Brasil ou o Banco Central.

**O problema.** O diretório é um JSON aninhado de cerca de 4 MB que mostra só a situação de agora.
Ele não diz quem entrou ou saiu, quem está numa versão antiga de uma API nem quais cadastros têm erro,
e o passado não fica guardado em lugar nenhum.

**O que o projeto faz.** Uma coleta por dia vira uma partição imutável (bronze). Dali saem tabelas
planas (prata), avaliadas por 19 regras de qualidade, carregadas no PostgreSQL e transformadas pelo dbt
em indicadores (ouro). Um painel mostra tudo, e cada etapa registra o próprio resultado.

![Painel com a coleta real de 28/12/2026: totais do ecossistema, marcas por API e a transição da v4 para a v5 em payments-pix](docs/dashboard.png)

*Coleta real de 28/12/2026, aba "Adoção e versões". As tabelas com nomes de instituições ficaram fora
da imagem, porque o projeto publica só números agregados ([LGPD.md](docs/LGPD.md)).*

## O que os dados mostram

Números preliminares, das coletas de 23/12 e 28/12/2026, com as regras na versão 2. Eles serão
refeitos com 30 dias de coleta. Cada número sai de uma consulta em [analysis/](analysis/README.md).

- **Tamanho.** 104 instituições, 205 marcas e 3.354 APIs ativas, em 57 famílias de API.
- **Versões.** Em 55 das 57 famílias, todas as marcas usam a mesma versão principal. As exceções são as
  duas famílias de pagamento (`payments-pix` e `payments-consents`), em transição da v4 para a v5: a
  v5 já está em 114 das 115 marcas (99%).
- **Qualidade.** Das 19 regras, só uma falha com os dados reais: 119 APIs (3,6%) com autocertificação
  vencida, em 19 instituições. O defeito é concentrado: duas instituições somam dois terços dos casos.
- **O que vem aí.** 143 das 171 marcas têm a certificação da API de consentimentos vencendo entre 09 e
  20/01/2027. Se não forem renovadas, a taxa de certificações vencidas passa de 3,6% para cerca de 8%.
- **Calibração.** Na primeira coleta, as regras apontaram 129 problemas. Seis eram regras erradas (um
  registro estrangeiro tratado como CNPJ e servidores sem APIs cobrados por descoberta), e foram
  corrigidas com um teste para cada caso real (regras INS-03 e SRV-03 no [DICIONARIO.md](docs/DICIONARIO.md)).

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

No Windows sem WSL2, instale o Make com `winget install GnuWin32.Make` e reabra o terminal.

O login do MinIO é o `MINIO_ROOT_USER` e o `MINIO_ROOT_PASSWORD` do seu `.env`.

Para ver o painel com histórico sem esperar vários dias, use `make demo` no lugar de `make run`.
Os dados são fictícios. Antes de passar para os reais, rode `make reset`, que **apaga** o banco e o lake.

### Usar a AWS S3 no lugar do MinIO

No `.env`, defina `LAKE_URI=s3://seu-bucket`, `AWS_DEFAULT_REGION`, `AWS_ACCESS_KEY_ID` e
`AWS_SECRET_ACCESS_KEY`, e deixe `S3_ENDPOINT_URL=` presente e vazio. Sem essas variáveis, o Compose
usa o MinIO local. O usuário IAM precisa só de `s3:ListBucket` e `s3:GetBucketLocation` no bucket e de
`s3:GetObject` e `s3:PutObject` nos objetos. Para levar o bronze já coletado, copie a pasta `bronze/` do MinIO para o bucket sem
sobrescrever o que já existe: o `ofm run` reconhece o dia e não coleta de novo.

### Coleta diária na nuvem (GitHub Actions)

O workflow `.github/workflows/ingest.yml` roda `ofm ingest` todo dia às 6h17 (Brasília), sem depender do
seu computador. Configure uma vez no GitHub, em Settings:

1. **Environments** > novo ambiente `coleta`, com *Deployment branches* restrito a `main`.
2. No ambiente, crie os **secrets** `AWS_ACCESS_KEY_ID` e `AWS_SECRET_ACCESS_KEY` (usuário IAM de
   permissão mínima) e as **variables** `LAKE_BUCKET` (só o nome do bucket) e `AWS_REGION`.
3. Em Actions > *Coleta diária* > *Run workflow*, faça um disparo de teste.

### Coleta diária das APIs das instituições

O workflow `.github/workflows/coleta_apis.yml` consulta todo dia, às 6h47 (Brasília), as APIs públicas de
métricas, status, outages, produtos e canais. Usa o mesmo ambiente `coleta` e grava um arquivo por coleta em
`bronze/apis/ingestion_date=AAAA-MM-DD/`. A execução fica vermelha quando menos de 30 instituições devolvem
métricas; mesmo assim, a coleta é guardada.

Para trazer as coletas para o computador (precisa da AWS CLI):

```bash
aws s3 sync s3://seu-bucket/bronze/apis coletas
mkdir -p saida && find coletas -name '*.tar.gz' -exec tar -xzf {} -C saida \;
```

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

- [Dicionário de dados e regras](docs/DICIONARIO.md)
- [Decisões técnicas](docs/DECISOES.md)
- [Dados pessoais e uso responsável](docs/LGPD.md)
- [Consultas de análise e resultados conferidos](analysis/README.md)
- Linhagem do dbt: `make docs`

## Limitações

- O histórico começa na primeira coleta; a fonte não publica o passado.
- "Versão antiga" é uma referência observada nos dados, e não o calendário regulatório.
- O diretório mostra o que foi **cadastrado**, e não se a API está respondendo.
