-- Uma linha por API publicada por marca (servidor de autorização) e por dia
select
    a.snapshot_date,
    a.api_resource_id,
    a.authorisation_server_id,
    a.organisation_id,
    s.friendly_name as brand_name,
    a.api_family_type,
    a.api_version,
    a.version_major,
    array[a.version_major, a.version_minor, a.version_patch] as version_sort,
    a.status,
    a.certification_status,
    a.certification_expiration_date
from {{ source('silver', 'api_resources') }} as a
left join {{ source('silver', 'authorisation_servers') }} as s
    on s.snapshot_date = a.snapshot_date
    and s.authorisation_server_id = a.authorisation_server_id
