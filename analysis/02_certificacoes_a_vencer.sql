-- Certificações que vencem nos próximos 60 dias.
--
-- Pergunta: no último dia coletado, quantas APIs ativas têm a certificação vencida ou vencendo em
-- até 60 dias, e em quantas marcas e instituições elas estão?
--
-- A janela conta a partir da data da coleta (`snapshot_date`), e não de hoje: assim o resultado é
-- o mesmo sempre que a consulta for refeita. APIs sem data de vencimento ou com certificação
-- `Deprecated`/`Rejected` ficam de fora (a mesma regra de API-05 em quality.py).
-- Só números agregados, sem nomes de instituição (ver docs/LGPD.md).
with ultimo as (
    select max(snapshot_date) as snapshot_date from silver.snapshots
),

certificadas as (
    select
        a.snapshot_date,
        a.api_family_type,
        a.certification_status,
        a.authorisation_server_id,
        a.organisation_id,
        a.certification_expiration_date - a.snapshot_date as dias_para_vencer
    from silver.api_resources as a
    inner join ultimo using (snapshot_date)
    where a.status = 'Active'
      and a.certification_expiration_date is not null
      and coalesce(a.certification_status, '') not in ('Deprecated', 'Rejected')
),

faixas as (
    select
        *,
        case
            when dias_para_vencer < 0 then '1. vencida'
            when dias_para_vencer <= 30 then '2. vence em 0 a 30 dias'
            when dias_para_vencer <= 60 then '3. vence em 31 a 60 dias'
            else '4. mais de 60 dias'
        end as faixa
    from certificadas
)

select
    snapshot_date,
    faixa,
    count(*) as apis,
    round(100.0 * count(*) / sum(count(*)) over (), 1) as pct_apis,
    count(distinct authorisation_server_id) as marcas,
    count(distinct organisation_id) as instituicoes,
    count(distinct api_family_type) as familias,
    string_agg(distinct certification_status, ', ') as status_certificacao
from faixas
group by snapshot_date, faixa
order by faixa;
