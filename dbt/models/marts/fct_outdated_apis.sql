-- Marcas cuja versão principal mais nova está atrás da referência do ecossistema.
-- A referência é observada nos dados, não é o calendário oficial de versões.
with major_adoption as (
    select
        a.snapshot_date,
        a.api_family_type,
        a.version_major,
        count(distinct a.authorisation_server_id) as brands
    from {{ ref('stg_api_resources') }} as a
    inner join {{ ref('stg_latest_snapshot') }} as l using (snapshot_date)
    where a.status = 'Active'
    group by 1, 2, 3
),

family as (
    select api_family_type, max(family_brands) as family_brands
    from {{ ref('fct_api_adoption') }}
    inner join {{ ref('stg_latest_snapshot') }} using (snapshot_date)
    group by 1
),

reference as (
    select m.snapshot_date, m.api_family_type, max(m.version_major) as reference_major
    from major_adoption as m
    inner join family as f using (api_family_type)
    where m.brands::numeric / f.family_brands >= {{ var('reference_adoption_share') }}
    group by 1, 2
),

newest_per_brand as (
    select distinct on (authorisation_server_id, api_family_type) a.*
    from {{ ref('stg_api_resources') }} as a
    inner join {{ ref('stg_latest_snapshot') }} as l using (snapshot_date)
    where a.status = 'Active'
    order by authorisation_server_id, api_family_type, version_sort desc
)

select
    n.snapshot_date,
    n.organisation_id,
    i.organisation_name,
    n.authorisation_server_id,
    n.brand_name,
    n.api_family_type,
    n.api_version,
    r.reference_major,
    r.reference_major - n.version_major as majors_behind
from newest_per_brand as n
inner join reference as r using (snapshot_date, api_family_type)
left join {{ ref('dim_institutions') }} as i using (organisation_id)
where n.version_major < r.reference_major
