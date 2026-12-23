select * from {{ ref('fct_quality_score') }}
where score not between 0 and 100
