# Open Finance Monitor: escopo e controle do projeto

Este é o documento de controle do projeto. Ele diz o que será feito, em que ordem, o que já está
pronto e qual é o próximo passo. Envie-o como contexto no início de cada conversa com a IA.

## 1. Onde estamos

| Campo | Valor |
|---|---|
| Atualizado em | 23/12/2026 |
| Fase atual | Fase 1: rodar com dados reais |
| Próximo item | **1.1** |
| Bloqueios | Nenhum |
| Primeira coleta real | Ainda não feita |

| Fase | Objetivo | Feitos |
|---|---|---|
| 0. Base | Código completo, testado com dados fictícios | 10 de 10 |
| 1. Dados reais | Subir o ambiente e coletar todo dia | 0 de 8 |
| 2. Calibração | Ajustar as regras ao que os dados reais mostrarem | 0 de 6 |
| 3. Análise | Transformar os dados em achados | 0 de 4 |
| 4. Nuvem | Coletar sem depender do seu computador | 0 de 5 |
| 5. Apresentação | Publicar e saber defender o projeto | 0 de 4 |

## 2. Como usar este documento

**Marcas:** `[ ]` a fazer, `[~]` em andamento, `[x]` feito, `[-]` descartado, com o motivo ao lado.

**Regras para a IA que receber este arquivo**

1. Leia a seção 1 e trabalhe no próximo item, a menos que Gustavo peça outro.
2. Trate um item por vez. Cite o ID (por exemplo, `1.3`) e diga quais arquivos vão mudar.
3. Marque `[x]` só quando o "Pronto quando" for comprovado por comando, teste ou print. Código
   escrito e não executado fica em `[~]`.
4. Não invente resultados. Se não puder executar algo, diga o comando e peça a saída a Gustavo.
5. Respeite a seção 5. Para mudar uma decisão, proponha a troca e registre-a em `DECISOES.md`.
6. Não inclua nada da lista "Fora do escopo" sem Gustavo aprovar.
7. Se um item mudar tabela, regra ou comando, atualize também `DICIONARIO.md` ou `README.md`.
8. Ao terminar, devolva as linhas alteradas deste arquivo: o item, a seção 1 e o diário (seção 6).
9. Explique o que foi feito de modo que Gustavo consiga defender em uma entrevista.

**Rotina de cada item:** criar a branch `item-1.3`, implementar, rodar `make lint` e `make test`,
conferir o "Pronto quando", marcar aqui e fazer o commit citando o ID.

## 3. O projeto em resumo

**Problema.** O diretório de participantes do Open Finance Brasil mostra só a situação de agora, em um
JSON aninhado. Ele não mostra o que mudou, quem está atrasado nem quais cadastros têm erro.

**Objetivo.** Coletar o diretório uma vez por dia, guardar o histórico e responder:

1. Quais APIs são oferecidas, por quantas marcas e em quais versões?
2. Quem entrou, saiu ou trocou de versão?
3. Quais cadastros têm problemas, e de que tipo?
4. O próprio pipeline está funcionando?

**Fluxo:** `ingest` (bronze) → `silver` (19 regras e quarentena) → `load` (PostgreSQL) → `gold` (dbt)
→ `alerts`. O dashboard lê o PostgreSQL, e o Airflow executa tudo às 6h17.

| Parte | Onde está |
|---|---|
| Comandos `ofm` | `src/ofmonitor/cli.py` |
| Coleta e bronze | `src/ofmonitor/ingest.py`, `src/ofmonitor/lake.py` |
| Colunas aceitas | `src/ofmonitor/flatten.py` |
| Regras de qualidade | `src/ofmonitor/quality.py` |
| Prata e bloqueio por volume | `src/ofmonitor/silver.py` |
| Carga e tabelas | `src/ofmonitor/warehouse.py`, `src/ofmonitor/ddl.sql` |
| Execuções e alertas | `src/ofmonitor/monitoring.py` |
| Modelos, snapshots e testes de dados | `dbt/` |
| Agendamento | `airflow/dags/open_finance_monitor.py` |
| Painel | `dashboard/app.py` |

**Fora do escopo**

- Dados de clientes, consentimentos ou transações.
- Chamar as APIs das instituições para medir disponibilidade: geraria tráfego em sistemas de terceiros.
- Substituir as ferramentas oficiais, como o Motor de Qualidade de Dados e a Plataforma de Coleta de Métricas.
- Tempo real, Spark ou Kubernetes: o arquivo tem cerca de 4 MB por dia.

## 4. Passo a passo e checklist

### Fase 0: base

Testada com 14 dias fictícios, PostgreSQL, dbt, Airflow 3.1 e um S3 simulado.

- [x] **0.1** Ingestão com retry, timeout, log JSON e uma única coleta por dia
- [x] **0.2** Data lake com bronze e prata por data, em disco ou S3
- [x] **0.3** 19 regras em 5 dimensões, quarentena e nota por instituição
- [x] **0.4** Carga no PostgreSQL que pode ser repetida sem duplicar
- [x] **0.5** Modelos, snapshots e testes no dbt
- [x] **0.6** Registro das execuções e alertas gravados no banco
- [x] **0.7** DAG do Airflow executada do início ao fim
- [x] **0.8** Dashboard com quatro abas
- [x] **0.9** 43 testes automatizados, com o pipeline completo entre eles
- [x] **0.10** Dicionário, decisões e página sobre LGPD

### Fase 1: dados reais

**Comece por aqui e não demore.** A fonte não publica o passado: dia sem coleta não se recupera.

- [ ] **1.1 Criar o repositório.** Extraia o projeto, rode `git init`, faça o primeiro commit e envie
  ao GitHub.
  *Pronto quando:* o repositório está no GitHub, sem `.env` nem a pasta `data/`.
- [ ] **1.2 Subir o ambiente.** Copie `.env.example` para `.env`, troque as senhas e rode `make up`.
  As imagens Docker ainda não foram construídas nenhuma vez, então pode haver ajustes.
  *Pronto quando:* `docker compose ps` mostra os quatro serviços ativos e as páginas do dashboard,
  do Airflow e do MinIO abrem.
- [ ] **1.3 Testar com a demonstração (opcional).** Rode `make demo` e veja o painel. Depois rode
  `make reset`, que **apaga** o banco e o lake, e `make up`.
  *Pronto quando:* o painel mostrou 14 dias fictícios e o banco foi limpo.
- [ ] **1.4 Fazer a primeira coleta real.** Rode `make run`.
  *Pronto quando:* as quatro etapas aparecem como "Concluída" na aba Operação e o aviso de dados
  fictícios não aparece.
- [ ] **1.5 Conferir os números com a fonte.** Compare o total de instituições do painel, somado às
  que estão em quarentena, com a quantidade de itens do JSON original.
  *Pronto quando:* os totais batem, ou a diferença está explicada no diário.
- [ ] **1.6 Procurar dados pessoais.** Confira todos os campos do arquivo completo, inclusive os que
  a prata descarta. Até agora, só cerca de 5% dele foi inspecionado.
  *Pronto quando:* `LGPD.md` registra o resultado da conferência completa.
- [ ] **1.7 Ligar a coleta diária.** Ative a DAG `open_finance_monitor` no Airflow e guarde o estado
  dele em um volume. Hoje, recriar o container apaga o histórico de execuções e desativa a DAG.
  *Pronto quando:* há duas coletas agendadas em dias seguidos e a DAG continua ativa após
  `make down` e `make up`.
- [ ] **1.8 Fazer o CI passar no GitHub.** Corrija o que falhar nos testes ou nas imagens.
  *Pronto quando:* o último commit da `main` está verde.

### Fase 2: calibração

- [ ] **2.1 Medir cada regra.** Copie a tabela "Falhas por regra" para o diário e veja de 5 a 10
  exemplos das que mais falham.
  *Pronto quando:* cada regra com falha está classificada como "defeito real" ou "regra errada".
- [ ] **2.2 Corrigir as regras erradas.** Ajuste `quality.py` e crie um teste com o caso real que
  motivou a mudança.
  *Pronto quando:* os testes passam e os exemplos legítimos não são mais acusados.
- [ ] **2.3 Reprocessar o histórico.** Para cada dia coletado, rode `ofm silver` e `ofm load` com
  `--date`. No fim, rode `ofm gold` uma vez.
  *Pronto quando:* todos os dias usam a mesma versão das regras.
- [ ] **2.4 Rever a referência de versão antiga.** Confira se o corte de 10% faz sentido nas famílias
  com mais marcas.
  *Pronto quando:* o valor de `reference_adoption_share` está justificado em `DECISOES.md`.
- [ ] **2.5 Rever os limites dos alertas.** Use as primeiras duas semanas de execuções reais.
  *Pronto quando:* os limites estão justificados e um alerta de teste foi disparado.
- [ ] **2.6 Receber alertas fora do painel (opcional).** Preencha `ALERT_WEBHOOK_URL`.
  *Pronto quando:* uma falha provocada gera uma mensagem no canal escolhido.

### Fase 3: análise

- [ ] **3.1 Juntar 30 dias de coleta.**
  *Pronto quando:* `silver.snapshots` tem 30 datas, com as falhas de coleta anotadas no diário.
- [ ] **3.2 Escrever três consultas de análise.** Sugestões: ritmo de adoção de uma versão nova,
  certificações que vencem em 60 dias e defeitos mais comuns.
  *Pronto quando:* as consultas estão em `analysis/`, com comentários e resultado conferido.
- [ ] **3.3 Escrever o relatório.** Uma página com três achados, o método e as limitações.
  *Pronto quando:* `docs/RELATORIO.md` existe e cada número pode ser refeito por uma consulta.
- [ ] **3.4 Conferir os termos de uso.** Leia os do portal do Open Finance Brasil antes de publicar.
  *Pronto quando:* a conclusão está em `LGPD.md`, e o relatório usa números agregados, sem ranking
  com nomes.

### Fase 4: nuvem

Pode ser antecipada se o seu computador ficar desligado às 6h17.

- [ ] **4.1 Estimar o custo.** Calcule armazenamento e requisições na calculadora do provedor e crie
  um alerta de gasto.
  *Pronto quando:* o custo mensal estimado está no diário e o alerta está ativo.
- [ ] **4.2 Criar o bucket.** Privado, com criptografia e versionamento.
  *Pronto quando:* o acesso público está bloqueado e isso foi testado.
- [ ] **4.3 Criar a permissão mínima.** Acesso apenas a esse bucket, sem chave no código.
  *Pronto quando:* a credencial funciona no bucket e falha em qualquer outro.
- [ ] **4.4 Agendar só a coleta.** Rode `ofm ingest` na nuvem, por exemplo com GitHub Actions. Essa
  etapa não precisa do banco: sem ele, a métrica fica apenas no log.
  *Pronto quando:* sete dias seguidos foram coletados com o seu computador desligado.
- [ ] **4.5 Processar a partir do bucket.** Deixe `LAKE_URI` e `S3_ENDPOINT_URL` configuráveis no
  Compose, que hoje aponta sempre para o MinIO, e copie o bronze antigo para o bucket.
  *Pronto quando:* o painel mostra o histórico completo lido do bucket.

### Fase 5: apresentação

- [ ] **5.1 Atualizar o README.** Troque a imagem fictícia por uma real, sem expor instituições, e
  inclua os achados.
  *Pronto quando:* quem abre o repositório entende o projeto sem rodar nada.
- [ ] **5.2 Rodar do zero.** Clone em outra pasta e siga só o README.
  *Pronto quando:* funcionou sem nenhum passo fora do README.
- [ ] **5.3 Atualizar currículo e portfólio.** Use apenas números que o projeto comprova.
  *Pronto quando:* o projeto aparece nos dois, com link.
- [ ] **5.4 Treinar a defesa.** Explique em voz alta, sem consultar, o fluxo completo, cada decisão
  da seção 5 e um erro que você corrigiu.
  *Pronto quando:* você consegue apresentar em 5 minutos.

**A candidatura não depende do fim do projeto.** Com a fase 1 concluída, ele já pode entrar no
currículo como "em andamento". Se o prazo for antes disso, candidate-se assim mesmo.

### Ideias para depois

Só entram em uma fase se Gustavo aprovar.

- [ ] **E.1** Tabela com o calendário oficial de versões, no lugar da referência observada
- [ ] **E.2** Modelos incrementais no dbt, quando o tempo da etapa `gold` incomodar
- [ ] **E.3** Banco não relacional para o JSON bruto, com a justificativa de uso
- [ ] **E.4** API de leitura em FastAPI sobre a camada ouro

## 5. Decisões que valem para todo o projeto

O motivo de cada uma está em [DECISOES.md](DECISOES.md).

- Nunca gravar os dados de hoje com data passada.
- CNPJ inválido reduz a nota, mas a instituição continua na base.
- Registro em quarentena é "não observado", e não "saiu".
- Mudanças são calculadas pelas partições diárias; os snapshots do dbt são complementares.
- "Versão antiga" é uma referência observada nos dados, e não o calendário oficial.
- Queda de mais de 20% nas instituições bloqueia o dia.
- Dados fictícios e reais não dividem o mesmo banco.
- Só entram na prata as colunas listadas em `flatten.py`.
- Senhas e chaves ficam fora do Git e fora das conversas com a IA.

## 6. Diário

Uma linha por item concluído ou problema relevante, com a mais recente em cima.

| Data | Item | O que aconteceu | Prova |
|---|---|---|---|
| 23/12/2026 | 0.1 a 0.10 | Base criada e testada com dados fictícios | 43 testes, 95% de cobertura |

## 7. Ligação com a vaga de Engenharia de Dados

| Atividade da vaga | Itens |
|---|---|
| Pipelines de integração e processamento | 0.1, 0.4, 0.7, 1.4, 1.7 |
| Data lake, data warehouse e nuvem | 0.2, 0.5, fase 4 |
| Qualidade e tratamento de inconsistências | 0.3, 2.1, 2.2 |
| Logs, indicadores e monitoramento | 0.6, 2.5, 2.6 |
| Consultas e análise | 3.2, 3.3 |
| Documentação técnica | 0.10, 5.1 |
| Governança e proteção de dados | 1.6, 3.4, 4.2, 4.3 |

## 8. Riscos

| Risco | O que fazer |
|---|---|
| A fonte muda de formato | O bronze guarda o original: ajustar `flatten.py` e refazer a prata |
| Arquivo truncado | O dia é bloqueado. Conferir e, se a queda for real, usar `--allow-drop` |
| Computador desligado no horário | Rodar `make run` no mesmo dia ou antecipar a fase 4 |
| Regra acusa quem está certo | Itens 2.1 e 2.2 |
| Nota interpretada como avaliação oficial | Aviso no painel e publicação só de números agregados |
