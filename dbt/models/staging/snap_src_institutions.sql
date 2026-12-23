select
    i.organisation_id, i.organisation_name, i.cnpj, i.status, i.size,
    l.collected_at
from {{ source('silver', 'institutions') }} as i
inner join {{ ref('stg_latest_snapshot') }} as l using (snapshot_date)
