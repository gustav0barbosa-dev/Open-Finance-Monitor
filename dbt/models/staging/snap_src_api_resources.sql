select
    a.api_resource_id, a.authorisation_server_id, a.organisation_id, a.api_family_type,
    a.api_version, a.status, a.certification_status, a.certification_expiration_date,
    l.collected_at
from {{ source('silver', 'api_resources') }} as a
inner join {{ ref('stg_latest_snapshot') }} as l using (snapshot_date)
