-- Todas as instituições já vistas, com o cadastro da última vez em que apareceram
with ranked as (
    select
        *,
        min(snapshot_date) over (partition by organisation_id) as first_seen,
        row_number() over (partition by organisation_id order by snapshot_date desc) as rn
    from {{ source('silver', 'institutions') }}
)

select
    r.organisation_id,
    r.organisation_name,
    r.legal_entity_name,
    r.cnpj,
    r.status,
    r.size,
    r.city,
    r.authorisation_servers,
    r.first_seen,
    r.snapshot_date as last_seen,
    r.snapshot_date = l.snapshot_date as is_current
from ranked as r
cross join {{ ref('stg_latest_snapshot') }} as l
where r.rn = 1
