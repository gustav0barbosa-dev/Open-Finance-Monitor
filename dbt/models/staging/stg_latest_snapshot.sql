select snapshot_date, collected_at, source
from {{ source('silver', 'snapshots') }}
order by snapshot_date desc
limit 1
