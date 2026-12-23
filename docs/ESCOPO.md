# Escopo do projeto

## Problema

O Open Finance Brasil depende de centenas de instituições manterem APIs publicadas, certificadas e
em versões compatíveis. O diretório de participantes mostra como isso está **agora**, em um JSON
aninhado. Ele não mostra o que mudou, quem está atrasado nem quais cadastros têm erro.

## Objetivo

Coletar o diretório uma vez por dia, guardar o histórico e responder a quatro perguntas:

1. Quais APIs são oferecidas, por quantas marcas e em quais versões?
2. Quem entrou, saiu ou trocou de versão desde a última coleta?
3. Quais cadastros têm problemas, e de que tipo?
4. O próprio pipeline está funcionando?

## Dentro do escopo

| # | Entrega | Pronto quando | Situação |
|---|---|---|---|
| 1 | Ingestão | Repete só erros temporários, tem timeout, gera log JSON e não baixa duas vezes no mesmo dia | Base pronta |
| 2 | Data lake | Bronze em JSON e prata em Parquet, por data, em disco ou S3/MinIO; ouro no PostgreSQL | Base pronta |
| 3 | Histórico | Entradas, saídas e trocas de versão conferidas por teste; snapshots SCD2 no dbt | Base pronta |
| 4 | Qualidade | 19 regras em 5 dimensões, quarentena e nota por instituição | Base pronta |
| 5 | Monitoramento | Cada etapa registra duração, volume e falha; alertas gravados e enviados por webhook | Base pronta |
| 6 | Dashboard | Quatro abas, sem cálculo de negócio na tela | Base pronta |
| 7 | Documentação | Dicionário, linhagem, decisões e LGPD | Base pronta |
| 8 | Dados reais | 30 dias seguidos de coleta e regras recalibradas com o que aparecer | **A fazer** |

"Base pronta" significa testada com dados fictícios. O item 8 é o que transforma a base em resultado.

## Fora do escopo

- Dados de clientes, consentimentos ou transações. O projeto usa só o diretório público.
- Chamar as APIs das instituições para medir disponibilidade. Isso geraria tráfego em sistemas de terceiros.
- Substituir as ferramentas oficiais, como o Motor de Qualidade de Dados e a Plataforma de Coleta de Métricas.
- Processamento em tempo real, Spark ou Kubernetes. O arquivo tem cerca de 4 MB por dia.

## Próximas fases

**Fase 1: dados reais.** Rodar a primeira coleta, conferir a taxa de falha de cada regra e ajustar
as que acusarem casos legítimos. Deixar a coleta diária ligada: dia perdido não se recupera.

**Fase 2: análise.** Escrever um relatório curto com três achados reais e tirar os prints do README.

**Fase 3: nuvem.** Apontar `LAKE_URI` para um bucket S3 privado e agendar a coleta fora do seu
computador, com permissão restrita ao bucket.

**Fase 4: extras, se fizer sentido.** Tabela com o calendário oficial de versões, para trocar a
referência observada pela regulatória, e modelos incrementais no dbt quando o volume pedir.

## Riscos

| Risco | Tratamento |
|---|---|
| A fonte muda de formato ou sai do ar | Bronze guarda o original; a prata pode ser refeita |
| Arquivo truncado parece saída em massa | Queda acima de 20% bloqueia o dia e gera alerta |
| Uma regra acusa quem está certo | A nota é critério deste projeto e pode ser recalibrada |
| Ranking público interpretado como avaliação oficial | Aviso no painel; ver [LGPD.md](LGPD.md) |
| Computador desligado no horário | Dia fica sem dado; resolvido na fase 3 |

## Relação com a vaga de Engenharia de Dados

| Atividade da vaga | Onde está no projeto |
|---|---|
| Pipelines de integração e processamento | `airflow/dags`, `src/ofmonitor/cli.py` |
| Data lake e data warehouse | `lake.py`, `warehouse.py`, `dbt/` |
| Integração com APIs e bancos | `ingest.py`, `warehouse.py` |
| Inconsistências e qualidade | `quality.py`, `quality.quarantine` |
| Logs e indicadores | `logs.py`, `monitoring.py` |
| Documentação técnica | `docs/`, `schema.yml` |
| Governança e proteção de dados | `LGPD.md`, allowlist em `flatten.py` |
