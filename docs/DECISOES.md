# Decisões técnicas

**1. A fonte só publica o presente.** Pedir uma data passada sem bronze gera erro. Baixar o arquivo
de hoje e gravá-lo com a data de ontem criaria um histórico falso.

**2. CNPJ inválido não vai para a quarentena.** Só vai para lá o registro que não dá para usar: sem
chave, duplicado, com versão ilegível ou URL inválida. Um CNPJ errado reduz a nota, mas a
instituição fica na base. Se ela saísse, suas APIs pareceriam ter sido desligadas.

**3. Quarentena não é saída.** Uma API ilegível por um dia é tratada como "não observada". A
comparação usa o último dia em que ela foi lida, então não surge uma falsa remoção.

**4. Mudanças vêm das partições diárias, e não dos snapshots do dbt.** Os snapshots mantêm o
histórico SCD2, mas dependem do momento em que rodam: um dia sem execução se perde. As partições
diárias podem ser reprocessadas e dão sempre o mesmo resultado. Nos snapshots, um registro em
quarentena aparece como encerrado e depois reaberto.

**5. CNPJ alfanumérico.** A validação aceita letras, conforme o formato adotado pela Receita
Federal em 2026.

**6. "Versão antiga" é uma referência observada.** O diretório não informa a versão vigente. O
projeto usa a maior versão principal já adotada por 10% das marcas da API. O corte evita que uma
única marca adiantada torne todas as outras atrasadas. Ele fica em `reference_adoption_share`.

*Revisão com dados reais (item 2.4, coletas de 23/12 e 28/12/2026): o corte fica em 10%.* Em 55 das
57 famílias de API só existe uma versão principal ativa, e a referência é ela, qualquer que seja o
corte. Nas outras duas (`payments-consents` e `payments-pix`, 115 marcas cada), a v5 está em 99% das
marcas e a v4 em 2%. Uma das duas marcas com v4 também publica v5 e não conta como atrasada. Assim,
qualquer corte entre 0% e 50% dá o mesmo resultado nos dois dias: uma marca atrasada nessas duas
famílias. Hoje o corte não decide nada. Ele só pesa quando uma versão principal nova começa a ser
adotada, e o número de marcas que ele exige depende do tamanho da família. Nas maiores (171 marcas),
10% exige 18 marcas na versão nova antes de apontar as outras; nas menores (9 marcas), basta uma, e
nessas a proteção contra a marca adiantada some. Ficam em aberto: rever o corte na primeira transição
de versão observada (3.1) e, se as famílias pequenas derem falso alarme, exigir também um número
mínimo de marcas (por exemplo, 2) além da proporção.

**7. Volume é comparado com o último dia válido.** Se fosse com o dia anterior, um arquivo truncado
viraria referência e o truncado seguinte passaria.

**8. PostgreSQL e pandas.** Bastam para cerca de 4 MB por dia. Spark acrescentaria operação sem ganho.

**9. Demonstração e dados reais não se misturam.** A carga recusa um banco que já tenha dados da
outra origem.

**10. MinIO vem da Chainguard.** A imagem `minio/minio` deixou de ser publicada no Docker Hub e no
Quay, e a tag fixada no Compose não pode mais ser baixada. O Compose usa `cgr.dev/chainguard/minio:latest`.
A tag `latest` não fixa a versão, então uma atualização da imagem pode mudar o comportamento. Se isso
acontecer, fixe um digest.

**11. Estado do Airflow em volume.** O modo `standalone` guarda o SQLite e os logs dentro do
container, então `down` apagava o histórico e desativava a DAG. O estado agora fica no volume
`airflow_state`, e `DAGS_ARE_PAUSED_AT_CREATION=false` faz a DAG nascer ativa.

**12. Lake configurável pelo `.env`.** O Compose lê `LAKE_URI`, `S3_ENDPOINT_URL` e as chaves `AWS_*`.
Sem elas, usa o MinIO local. `S3_ENDPOINT_URL` usa `${VAR-padrão}`, sem `:`, para que um valor vazio
(necessário na AWS) não caia no MinIO. O `ensure_bucket` usa `head_bucket`, porque a permissão mínima
do IAM nega `list_buckets`.

**13. Coleta na nuvem com chave IAM em GitHub Secrets.** O OIDC não está disponível no plano
gratuito, então o workflow `ingest.yml` usa a chave do usuário `ofm-ingest`, guardada em um
Environment (`coleta`) restrito à branch `main`. A permissão é mínima (só o bucket do projeto), o que
limita o estrago de um vazamento. Como a fonte só publica o estado do dia, um dia perdido não se
recupera, e a coleta na nuvem protege contra o computador desligado às 6h17. Roda só `ofm ingest`, sem
banco; o Airflow local segue ativo e o `ingest` ignora um dia já coletado, então não há duplicação.
Migração para OIDC prevista após o upgrade do plano, com limite de gasto definido. A chave deve ser
trocada de tempos em tempos e nunca impressa nos logs.

**14. Versão das regras gravada com a prata.** Mudar uma regra muda o resultado dos dias já
processados, e sem registro não dá para saber se dois dias são comparáveis. `RULES_VERSION`, em
`quality.py`, sobe a cada mudança que possa alterar um resultado. A prata grava a versão em
`quality.rule_results`, e a carga a copia para `silver.snapshots`. A versão vem da partição, e não do
código que carrega: uma prata antiga carregada por código novo continua com a versão antiga (ou nula,
se é anterior ao controle), e uma partição com duas versões é recusada. Depois de subir a versão, o
histórico é reprocessado com `ofm silver` e `ofm load` por dia e um `ofm gold` no fim (item 2.3).

**15. Coleta das APIs em workflow separado, com o resultado só no bucket.** O `coleta_apis.yml` não
divide o job com o `ingest.yml`: uma falha nas APIs das instituições não pode impedir a coleta do
Diretório. A resposta original vai compactada para `bronze/apis/` no bucket privado, porque artifacts e
commits deste repositório são públicos. APIs que respondem 401 ou 403 não são repetidas nem contornadas.
