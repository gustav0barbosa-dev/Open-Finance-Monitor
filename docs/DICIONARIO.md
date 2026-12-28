# Dicionário de dados

**Marca** é um servidor de autorização: o nome que o cliente vê ao escolher o banco. Uma
instituição pode ter várias marcas. **Família** é o tipo da API, como `accounts` ou `payments-pix`.

## Data lake

| Caminho | Conteúdo |
|---|---|
| `bronze/participants/ingestion_date=AAAA-MM-DD/participants.json.gz` | Resposta original |
| `bronze/participants/ingestion_date=AAAA-MM-DD/manifest.json` | Origem, horário, tamanho e SHA-256 |
| `silver/<tabela>/snapshot_date=AAAA-MM-DD/part-0.parquet` | Tabela plana e tipada |

## Prata (`silver`): chave = `snapshot_date` + identificador

| Tabela | Uma linha por | Colunas principais |
|---|---|---|
| `snapshots` | coleta | `collected_at`, `source` (`directory` ou `demo`), `sha256`, `organisations`, `rules_version` (versão das regras da prata carregada; desde o item 2.3, nula antes) |
| `institutions` | instituição | `organisation_id`, `organisation_name`, `cnpj` (só letras e números), `status`, `size`, `country` (desde o item 2.2; nulo antes) |
| `authorisation_servers` | marca | `authorisation_server_id`, `friendly_name`, `issuer`, `supports_dcr`, `api_resources` (quantas APIs publica; desde o item 2.2, nulo antes) |
| `api_resources` | API publicada | `api_family_type`, `api_version`, `version_major`, `certification_status`, `certification_expiration_date` |
| `api_endpoints` | endpoint | `api_discovery_id`, `api_resource_id`, `api_endpoint` |

## Qualidade (`quality`)

| Tabela | Conteúdo |
|---|---|
| `rules` | Catálogo das regras |
| `rule_results` | Avaliados e falhas por instituição, regra e dia, com a `rules_version` que os gerou (`RULES_VERSION` em `quality.py`) |
| `issues` | Cada falha, com o valor encontrado |
| `quarantine` | Registros retirados da base e o motivo |

### Regras

| Regra | Tabela | Dimensão | O que confere | Efeito | Peso |
|---|---|---|---|---|---|
| INS-01 | `institutions` | completude | Tem identificador e nome | Quarentena | 3 |
| INS-02 | `institutions` | unicidade | Identificador não se repete | Quarentena | 3 |
| INS-03 | `institutions` | validade | CNPJ tem dígito verificador correto (não se aplica se `country` não for `BR`; sem país, vale) | Reduz nota | 3 |
| INS-04 | `institutions` | completude | Tem razão social e status | Reduz nota | 1 |
| SRV-01 | `authorisation_servers` | completude | Tem identificador e instituição | Quarentena | 3 |
| SRV-02 | `authorisation_servers` | unicidade | Identificador não se repete | Quarentena | 3 |
| SRV-03 | `authorisation_servers` | completude | Tem nome para o cliente e documento de descoberta OpenID (não se aplica a servidor sem APIs) | Reduz nota | 2 |
| SRV-04 | `authorisation_servers` | validade | Issuer e documento de descoberta são URLs https | Reduz nota | 2 |
| API-01 | `api_resources` | completude | Tem identificador, família e versão | Quarentena | 3 |
| API-02 | `api_resources` | unicidade | Identificador não se repete | Quarentena | 3 |
| API-03 | `api_resources` | validade | Versão segue o formato 1.2.3 | Quarentena | 3 |
| API-04 | `api_resources` | validade | Datas de certificação válidas, em ordem e de até 5 anos | Reduz nota | 2 |
| API-05 | `api_resources` | atualidade | Certificação não está vencida (não se aplica a `Deprecated` nem `Rejected`) | Reduz nota | 3 |
| API-06 | `api_resources` | completude | Publica ao menos um endpoint | Reduz nota | 2 |
| API-07 | `api_resources` | completude | Tem link para a evidência de certificação (não se aplica a `Deprecated` nem `Rejected`) | Reduz nota | 1 |
| END-01 | `api_endpoints` | completude | Tem identificador e URL | Quarentena | 1 |
| END-02 | `api_endpoints` | unicidade | Identificador não se repete | Quarentena | 1 |
| END-03 | `api_endpoints` | validade | URL é https e tem domínio | Quarentena | 1 |
| END-04 | `api_endpoints` | consistencia | Versão na URL (/v2/) bate com a versão declarada | Reduz nota | 1 |

**Nota** = 100 × soma(peso × proporção aprovada) ÷ soma(pesos), só com as regras aplicáveis.

## Ouro (`gold`) e histórico (`history`)

| Tabela | Uma linha por | Observação |
|---|---|---|
| `gold.dim_institutions` | instituição | `is_current` diz se ela está na última coleta |
| `gold.fct_api_adoption` | dia, API e versão | `brand_share` pode somar mais de 1: uma marca pode manter duas versões |
| `gold.fct_outdated_apis` | marca e API atrasada | Só a última coleta |
| `gold.fct_quality_score` | instituição e dia | Nota geral e por dimensão |
| `gold.fct_ecosystem_changes` | mudança | Quando a instituição entra ou sai, suas APIs não são listadas uma a uma |
| `history.snap_institutions` | período de validade | SCD2 do cadastro |
| `history.snap_api_resources` | período de validade | SCD2 de versão e certificação |

## Monitoramento (`monitoring`)

| Tabela | Conteúdo |
|---|---|
| `pipeline_runs` | Cada execução de etapa: duração, volumes, situação e erro |
| `alerts` | Alertas do dia: falha, dia sem carga, quarentena acima de 5%, etapa 3 vezes mais lenta |
