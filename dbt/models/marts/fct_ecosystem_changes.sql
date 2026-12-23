-- O que mudou entre uma coleta e a anterior: entradas, saídas e trocas de versão.
--
-- Registro em quarentena é "não observado", e não "saiu". Por isso cada item é comparado
-- com o último dia em que foi observado, pulando os dias em que estava ilegível.
with days as (
    select snapshot_date from {{ source('silver', 'snapshots') }}
),

-- ── Instituições ────────────────────────────────────────────────────────────
institution_days as (
    select d.snapshot_date, k.organisation_id, i.organisation_id is not null as is_present
    from days as d
    cross join (select distinct organisation_id from {{ source('silver', 'institutions') }}) as k
    left join {{ source('silver', 'institutions') }} as i
        on i.snapshot_date = d.snapshot_date and i.organisation_id = k.organisation_id
    where i.organisation_id is not null
        or not exists (
            select 1 from {{ source('quality', 'quarantine') }} as q
            where q.source_table = 'institutions'
                and q.snapshot_date = d.snapshot_date
                and q.record_key = k.organisation_id
        )
),

institution_changes as (
    select
        *,
        lag(is_present) over (partition by organisation_id order by snapshot_date) as was_present
    from institution_days
),

-- ── APIs: conjunto de versões ativas por marca e família ─────────────────────
api_state as (
    select
        snapshot_date,
        authorisation_server_id,
        api_family_type,
        min(organisation_id) as organisation_id,
        min(brand_name) as brand_name,
        string_agg(distinct api_version, ', ' order by api_version) as versions
    from {{ ref('stg_api_resources') }}
    where status = 'Active'
    group by 1, 2, 3
),

api_keys as (
    select
        authorisation_server_id,
        api_family_type,
        min(organisation_id) as organisation_id,
        min(brand_name) as brand_name
    from api_state
    group by 1, 2
),

unreadable as (
    select distinct
        snapshot_date,
        payload ->> 'authorisation_server_id' as authorisation_server_id,
        payload ->> 'api_family_type' as api_family_type
    from {{ source('quality', 'quarantine') }}
    where source_table = 'api_resources'
),

api_days as (
    select
        d.snapshot_date,
        k.authorisation_server_id,
        k.api_family_type,
        k.organisation_id,
        k.brand_name,
        s.versions,
        lag(s.versions) over w as previous_versions,
        row_number() over w as n
    from days as d
    cross join api_keys as k
    left join api_state as s
        on s.snapshot_date = d.snapshot_date
        and s.authorisation_server_id = k.authorisation_server_id
        and s.api_family_type = k.api_family_type
    where not exists (
        select 1 from unreadable as u
        where u.snapshot_date = d.snapshot_date
            and u.authorisation_server_id = k.authorisation_server_id
            and u.api_family_type = k.api_family_type
    )
    window w as (partition by k.authorisation_server_id, k.api_family_type order by d.snapshot_date)
),

all_changes as (
    select
        snapshot_date,
        case when is_present then 'INSTITUICAO_ENTROU' else 'INSTITUICAO_SAIU' end as change_type,
        organisation_id,
        null as authorisation_server_id,
        null as brand_name,
        null as api_family_type,
        null as previous_versions,
        null as versions
    from institution_changes
    where was_present is not null and is_present != was_present

    union all

    select
        snapshot_date,
        case
            when previous_versions is null then 'API_ADICIONADA'
            when versions is null then 'API_REMOVIDA'
            else 'VERSAO_ALTERADA'
        end,
        organisation_id,
        authorisation_server_id,
        brand_name,
        api_family_type,
        previous_versions,
        versions
    from api_days as a
    where n > 1 and versions is distinct from previous_versions
        -- Quando a instituição entra ou sai, isso já resume o que houve com as APIs dela
        and not exists (
            select 1 from institution_changes as ic
            where ic.organisation_id = a.organisation_id
                and ic.snapshot_date = a.snapshot_date
                and ic.was_present is not null and ic.is_present != ic.was_present
        )
)

select c.*, i.organisation_name
from all_changes as c
left join {{ ref('dim_institutions') }} as i using (organisation_id)
