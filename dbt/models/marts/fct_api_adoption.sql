-- Quantas marcas oferecem cada versão de cada API, por dia
with totals as (
    select
        snapshot_date,
        api_family_type,
        count(distinct authorisation_server_id) as family_brands
    from {{ ref('stg_api_resources') }}
    where status = 'Active'
    group by 1, 2
)

select
    a.snapshot_date,
    a.api_family_type,
    a.api_version,
    a.version_major,
    a.version_sort,
    count(distinct a.authorisation_server_id) as brands,
    count(distinct a.organisation_id) as institutions,
    t.family_brands,
    round(count(distinct a.authorisation_server_id)::numeric / t.family_brands, 4) as brand_share
from {{ ref('stg_api_resources') }} as a
inner join totals as t using (snapshot_date, api_family_type)
where a.status = 'Active'
group by a.snapshot_date, a.api_family_type, a.api_version, a.version_major, a.version_sort,
    t.family_brands
