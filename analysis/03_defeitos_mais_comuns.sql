-- Defeitos mais comuns nos cadastros.
--
-- Pergunta: por dia, quais regras de qualidade mais falham, em que dimensão, com que taxa, em
-- quantas instituições, e quão concentradas estão as falhas?
--
-- `taxa_falha` = falhas / registros avaliados (registros em que a regra se aplica). A concentração
-- mostra a parcela das falhas que está nas 2 instituições com mais falhas daquela regra, sem dizer
-- quais são. Só regras com ao menos uma falha. A coluna `rules_version` mostra com que versão das
-- regras o dia foi avaliado: compare dias só quando ela for igual (decisão 14 em docs/DECISOES.md).
with por_instituicao as (
    select
        r.snapshot_date,
        r.rule_id,
        r.organisation_id,
        r.evaluated,
        r.failed,
        row_number() over (
            partition by r.snapshot_date, r.rule_id order by r.failed desc, r.organisation_id
        ) as posicao
    from quality.rule_results as r
)

select
    p.snapshot_date,
    s.rules_version,
    p.rule_id,
    u.dimension,
    u.severity,
    sum(p.failed) as falhas,
    sum(p.evaluated) as avaliados,
    round(100.0 * sum(p.failed) / sum(p.evaluated), 2) as taxa_falha_pct,
    count(*) filter (where p.failed > 0) as instituicoes_com_falha,
    round(100.0 * sum(p.failed) filter (where p.posicao <= 2) / sum(p.failed), 1)
        as pct_nas_2_maiores
from por_instituicao as p
inner join quality.rules as u using (rule_id)
inner join silver.snapshots as s using (snapshot_date)
group by p.snapshot_date, s.rules_version, p.rule_id, u.dimension, u.severity
having sum(p.failed) > 0
order by p.snapshot_date, falhas desc;
