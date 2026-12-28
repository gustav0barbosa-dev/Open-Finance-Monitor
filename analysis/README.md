# Consultas de análise

Três consultas em SQL sobre o PostgreSQL do projeto (prata, qualidade e as views de staging do dbt).
Elas mostram só números agregados, sem nomes de instituição (ver [LGPD.md](../docs/LGPD.md)).

| Arquivo | Pergunta |
|---|---|
| [01_adocao_versao_nova.sql](01_adocao_versao_nova.sql) | Nas famílias de API em transição, que parcela das marcas já oferece a versão principal mais nova, a cada coleta? |
| [02_certificacoes_a_vencer.sql](02_certificacoes_a_vencer.sql) | No último dia coletado, quantas APIs ativas têm a certificação vencida ou vencendo em até 60 dias? |
| [03_defeitos_mais_comuns.sql](03_defeitos_mais_comuns.sql) | Por dia, quais regras de qualidade mais falham, com que taxa e com que concentração? |

## Como rodar

Com o ambiente no ar (`docker compose up -d`) e depois de `ofm gold`, que cria as views de staging:

```bash
docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < analysis/01_adocao_versao_nova.sql
```

O resultado muda a cada coleta. A consulta 2 conta os dias a partir da data da coleta, e não de hoje,
então refazê-la sobre os mesmos dados dá sempre o mesmo resultado.

## Resultado conferido (coletas de 23/12 e 28/12/2026, regras na versão 2)

**1. Adoção da versão nova.** Só duas famílias estão em transição, `payments-consents` e
`payments-pix`, as duas da v4 para a v5. A v5 está em 99,2% das marcas em 23/12 (117 de 118) e em 99,1%
em 28/12 (114 de 115). Os −0,1 ponto percentual não significam marcas voltando para a v4: três marcas
deixaram de publicar a família entre as duas coletas, e o denominador caiu de 118 para 115. Com só
duas coletas, a consulta ainda não mede um ritmo; ela passa a medir quando houver 30 dias (item 3.1)
ou uma transição nova.

**2. Certificações a vencer (28/12).** De 3.313 APIs ativas com certificação válida para a regra:

| Faixa | APIs | % | Marcas | Instituições | Famílias |
|---|---|---|---|---|---|
| Vencida | 119 | 3,6 | 31 | 19 | 19 |
| Vence em 0 a 30 dias | 144 | 4,3 | 143 | 52 | 2 |
| Vence em 31 a 60 dias | 243 | 7,3 | 156 | 57 | 9 |
| Mais de 60 dias | 2.807 | 84,7 | 203 | 98 | 56 |

Todas são `Self-Certified`. As 119 vencidas são as mesmas 119 falhas de API-05 em 28/12. A faixa de
0 a 30 dias é quase toda de uma família: 143 APIs de `consents`, uma por marca (143 das 171 marcas da
família), vencem entre 09/01 e 20/01/2027. É provável que seja uma janela de renovação comum, e não
um defeito: vale acompanhar se elas são renovadas ou se viram falhas de API-05 em janeiro.

**3. Defeitos mais comuns.** Na versão 2 das regras, só a API-05 (certificação vencida, dimensão
atualidade, efeito "reduz nota") falha:

| Dia | Falhas | Avaliadas | Taxa | Instituições | % nas 2 maiores |
|---|---|---|---|---|---|
| 23/12 | 123 | 3.365 | 3,66% | 19 | 68,3 |
| 28/12 | 119 | 3.313 | 3,59% | 19 | 67,2 |

Conferência: as 3.365 avaliadas de 23/12 são as 3.391 do item 2.1 menos as 26 APIs `Rejected`, que a
versão 2 deixou de avaliar. Os 68,3% batem com o "84 das 123" do diagnóstico do 2.1. Dois terços das
falhas estão em duas instituições: o defeito é concentrado, não espalhado pelo ecossistema.
