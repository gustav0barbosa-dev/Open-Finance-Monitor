-- Reconciliação: válidas + quarentena precisa ser igual ao total recebido da fonte
select s.snapshot_date, s.organisations, coalesce(v.n, 0) as valid, coalesce(q.n, 0) as quarantined
from {{ source('silver', 'snapshots') }} as s
left join (
    select snapshot_date, count(*) as n from {{ source('silver', 'institutions') }} group by 1
) as v using (snapshot_date)
left join (
    select snapshot_date, count(*) as n from {{ source('quality', 'quarantine') }}
    where source_table = 'institutions' group by 1
) as q using (snapshot_date)
where s.organisations != coalesce(v.n, 0) + coalesce(q.n, 0)
