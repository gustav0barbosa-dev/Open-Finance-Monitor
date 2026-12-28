-- Ritmo de adoção de uma versão principal nova.
--
-- Pergunta: nas famílias de API em transição (mais de uma versão principal ativa), que parcela das
-- marcas já oferece a versão principal mais nova, dia a dia, e quanto isso andou desde a coleta
-- anterior?
--
-- Unidade: marca (servidor de autorização) com ao menos uma API `Active` na família. Uma marca que
-- publica v4 e v5 conta como adotante da v5. A variação é entre coletas, não entre dias corridos:
-- há dias perdidos (24 a 27/12/2026), então a coluna `dias_desde_anterior` mostra o intervalo.
-- Só números agregados, sem nomes de instituição (ver docs/LGPD.md).
with ativas as (
    select snapshot_date, api_family_type, authorisation_server_id, version_major
    from staging.stg_api_resources
    where status = 'Active'
),

em_transicao as (
    -- famílias que tiveram mais de uma versão principal ativa em algum dia coletado
    select api_family_type
    from ativas
    group by api_family_type
    having count(distinct version_major) > 1
),

mais_nova as (
    select api_family_type, max(version_major) as versao_nova
    from ativas
    where api_family_type in (select api_family_type from em_transicao)
    group by api_family_type
),

por_dia as (
    select
        a.snapshot_date,
        a.api_family_type,
        m.versao_nova,
        count(distinct a.authorisation_server_id) as marcas,
        count(distinct a.authorisation_server_id)
            filter (where a.version_major = m.versao_nova) as marcas_na_nova
    from ativas as a
    inner join mais_nova as m using (api_family_type)
    group by 1, 2, 3
)

select
    snapshot_date,
    api_family_type,
    'v' || versao_nova as versao_nova,
    marcas,
    marcas_na_nova,
    round(100.0 * marcas_na_nova / marcas, 1) as pct_na_nova,
    round(100.0 * marcas_na_nova / marcas, 1)
        - lag(round(100.0 * marcas_na_nova / marcas, 1)) over w as variacao_pp,
    snapshot_date - lag(snapshot_date) over w as dias_desde_anterior
from por_dia
window w as (partition by api_family_type order by snapshot_date)
order by api_family_type, snapshot_date;
