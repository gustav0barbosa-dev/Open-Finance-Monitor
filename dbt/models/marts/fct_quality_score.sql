-- Nota de 0 a 100 por instituição e dia.
-- Cada regra vale seu peso vezes a proporção de registros aprovados; uma instituição com
-- muitas APIs não é punida nem beneficiada pelo volume.
with scored as (
    select
        r.snapshot_date,
        r.organisation_id,
        u.dimension,
        u.weight,
        1 - r.failed::numeric / r.evaluated as pass_rate,
        r.failed
    from {{ source('quality', 'rule_results') }} as r
    inner join {{ source('quality', 'rules') }} as u using (rule_id)
)

select
    s.snapshot_date,
    s.organisation_id,
    i.organisation_name,
    round(100 * sum(weight * pass_rate) / sum(weight), 1) as score,
    {% for dimension in ['completude', 'validade', 'unicidade', 'atualidade', 'consistencia'] -%}
    round(
        100 * sum(weight * pass_rate) filter (where dimension = '{{ dimension }}')
        / sum(weight) filter (where dimension = '{{ dimension }}'), 1
    ) as {{ dimension }},
    {% endfor -%}
    sum(s.failed) as failures
from scored as s
left join {{ ref('dim_institutions') }} as i using (organisation_id)
group by s.snapshot_date, s.organisation_id, i.organisation_name
