select snapshot_date, organisation_id
from {{ ref('fct_quality_score') }}
group by 1, 2
having count(*) > 1
