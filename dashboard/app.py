"""Painel do ecossistema Open Finance. Lê só as tabelas prontas do PostgreSQL."""

import pandas as pd
import plotly.graph_objects as go
import psycopg
import streamlit as st

from ofmonitor.config import Settings

BLUE, INK, MUTED, GRID = "#257de0", "#191919", "#666666", "#e7e7e7"
# Versões têm ordem, então usam um só tom: quanto mais nova, mais escura
VERSION_RAMP = ["#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]
CHANGE_LABELS = {
    "INSTITUICAO_ENTROU": "Instituição entrou",
    "INSTITUICAO_SAIU": "Instituição saiu",
    "API_ADICIONADA": "API adicionada",
    "API_REMOVIDA": "API removida",
    "VERSAO_ALTERADA": "Versão alterada",
}
DIMENSIONS = {
    "completude": "Completude",
    "validade": "Validade",
    "unicidade": "Unicidade",
    "atualidade": "Atualidade",
    "consistencia": "Consistência",
}

st.set_page_config(page_title="Monitor do Open Finance", layout="wide")


@st.cache_data(ttl=300)
def query(sql: str, params: tuple = ()) -> pd.DataFrame:
    with psycopg.connect(**Settings().pg_dsn) as conn:
        cur = conn.execute(sql, params)
        return pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])


def number(value) -> str:
    return f"{int(value):,}".replace(",", ".")


def style(fig: go.Figure, height: int) -> go.Figure:
    fig.update_layout(
        height=height,
        margin={"l": 0, "r": 24, "t": 8, "b": 0},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"color": INK, "size": 13},
        separators=",.",
        hoverlabel={"bgcolor": "#ffffff", "font": {"color": INK}},
        legend={"orientation": "h", "y": 1.02, "yanchor": "bottom", "x": 0, "title": None},
    )
    fig.update_xaxes(
        gridcolor=GRID, zeroline=False, tickfont={"color": MUTED}, fixedrange=True, automargin=True
    )
    fig.update_yaxes(
        gridcolor=GRID, zeroline=False, tickfont={"color": MUTED}, fixedrange=True, automargin=True
    )
    return fig


def table(df: pd.DataFrame, columns: dict) -> None:
    texts = df.select_dtypes(exclude="number").columns
    df = df.assign(**{c: df[c].astype(object).where(df[c].notna(), "–") for c in texts})
    st.dataframe(df, hide_index=True, width="stretch", column_config=columns)


def show(fig: go.Figure) -> None:
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, theme=None)


# ── Cabeçalho ────────────────────────────────────────────────────────────────

st.title("Monitor do ecossistema Open Finance Brasil")

try:
    snapshots = query("SELECT * FROM silver.snapshots ORDER BY snapshot_date DESC LIMIT 2")
    summary = query("""
        SELECT
          (SELECT count(*) FROM gold.dim_institutions WHERE is_current) AS institutions,
          (SELECT count(DISTINCT authorisation_server_id) FROM staging.stg_api_resources
             JOIN staging.stg_latest_snapshot USING (snapshot_date)) AS brands,
          (SELECT count(*) FROM staging.stg_api_resources
             JOIN staging.stg_latest_snapshot USING (snapshot_date)
           WHERE status = 'Active') AS apis,
          (SELECT count(*) FROM gold.fct_outdated_apis) AS outdated
    """).iloc[0]
except psycopg.errors.UndefinedTable:
    st.info("Ainda não há dados. Rode `make demo` ou `make run` e recarregue a página.")
    st.stop()
except psycopg.OperationalError:
    st.error("Não foi possível conectar ao PostgreSQL. Confira se ele está no ar e o arquivo .env.")
    st.stop()

if snapshots.empty:
    st.info("Ainda não há coletas carregadas. Rode `make demo` ou `make run`.")
    st.stop()

latest = snapshots.iloc[0]
day = latest["snapshot_date"]
if latest["source"] == "demo":
    st.warning("Dados fictícios de demonstração. Nenhuma instituição mostrada aqui é real.")
st.caption(
    f"Coleta de {day:%d/%m/%Y}. Projeto acadêmico independente, sem vínculo com a Associação "
    "Open Finance Brasil ou o Banco Central."
)

cols = st.columns(4)
cols[0].metric("Instituições", number(summary["institutions"]))
cols[1].metric("Marcas com API", number(summary["brands"]))
cols[2].metric("APIs ativas", number(summary["apis"]))
cols[3].metric("APIs com versão antiga", number(summary["outdated"]))

adoption_tab, changes_tab, quality_tab, operation_tab = st.tabs(
    ["Adoção e versões", "Mudanças", "Qualidade", "Operação"]
)

# ── Adoção ───────────────────────────────────────────────────────────────────

with adoption_tab:
    adoption = query(
        "SELECT * FROM gold.fct_api_adoption WHERE snapshot_date = %s "
        "ORDER BY family_brands DESC, api_family_type, version_sort",
        (day,),
    )
    st.subheader("Marcas que oferecem cada API")
    families = adoption.drop_duplicates("api_family_type").head(20)
    fig = go.Figure(
        go.Bar(
            y=families["api_family_type"],
            x=families["family_brands"],
            orientation="h",
            marker={"color": BLUE, "cornerradius": 4},
            text=families["family_brands"],
            textposition="outside",
            hovertemplate="%{y}: %{x} marcas<extra></extra>",
        )
    )
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(showticklabels=False, showgrid=False)
    show(style(fig, 60 + 30 * len(families)))
    if adoption["api_family_type"].nunique() > 20:
        st.caption("As 20 famílias com mais marcas.")

    st.subheader("Versões em uso ao longo do tempo")
    family = st.selectbox("API", sorted(adoption["api_family_type"].unique()))
    history = query(
        "SELECT * FROM gold.fct_api_adoption WHERE api_family_type = %s "
        "ORDER BY version_sort, snapshot_date",
        (family,),
    )
    versions = list(dict.fromkeys(history["api_version"]))
    shown = versions[-len(VERSION_RAMP) :]
    fig = go.Figure()
    ramp = VERSION_RAMP[-len(shown) :] if len(shown) != 2 else [VERSION_RAMP[0], VERSION_RAMP[2]]
    for version, color in zip(shown, ramp, strict=True):
        part = history[history["api_version"] == version]
        fig.add_scatter(
            x=part["snapshot_date"],
            y=part["brands"],
            name=version,
            mode="lines+markers",
            line={"color": color, "width": 2},
            marker={"size": 8},
            hovertemplate="%{y} marcas",
        )
    fig.update_layout(hovermode="x unified", showlegend=True)
    fig.update_yaxes(rangemode="tozero", title={"text": "Marcas", "standoff": 16})
    fig.update_xaxes(tickformat="%d/%m", hoverformat="%d/%m/%Y")
    show(style(fig, 320))
    if len(versions) > len(shown):
        st.caption(f"As {len(shown)} versões mais novas, de {len(versions)}.")

    st.subheader("Quem está em versão antiga")
    st.caption(
        "Compara a versão principal com a maior já usada por ao menos 10% das marcas da mesma "
        "API. É uma referência observada nos dados, não o calendário oficial."
    )
    outdated = query("""SELECT organisation_name, brand_name, api_family_type, api_version,
                               reference_major, majors_behind
                        FROM gold.fct_outdated_apis
                        ORDER BY majors_behind DESC, organisation_name, api_family_type""")
    table(
        outdated,
        {
            "organisation_name": "Instituição",
            "brand_name": "Marca",
            "api_family_type": "API",
            "api_version": "Versão em uso",
            "reference_major": "Versão principal de referência",
            "majors_behind": "Versões atrás",
        },
    )

# ── Mudanças ─────────────────────────────────────────────────────────────────

with changes_tab:
    changes = query("""SELECT snapshot_date, change_type, organisation_name, brand_name,
                              api_family_type, previous_versions, versions
                       FROM gold.fct_ecosystem_changes
                       ORDER BY snapshot_date DESC, organisation_name, api_family_type""")
    changes["change_type"] = changes["change_type"].map(CHANGE_LABELS)
    st.subheader("O que mudou entre as coletas")
    if changes.empty:
        st.info("Nenhuma mudança até agora. São necessárias pelo menos duas coletas.")
    else:
        picked = st.multiselect(
            "Tipo de mudança",
            list(CHANGE_LABELS.values()),
            placeholder="Todos os tipos",
        )
        view = changes[changes["change_type"].isin(picked)] if picked else changes
        table(
            view,
            {
                "snapshot_date": st.column_config.DateColumn("Data", format="DD/MM/YYYY"),
                "change_type": "Mudança",
                "organisation_name": "Instituição",
                "brand_name": "Marca",
                "api_family_type": "API",
                "previous_versions": "Antes",
                "versions": "Depois",
            },
        )

# ── Qualidade ────────────────────────────────────────────────────────────────

with quality_tab:
    scores = query(
        "SELECT * FROM gold.fct_quality_score WHERE snapshot_date = %s "
        "ORDER BY score, organisation_name",
        (day,),
    )
    numeric = ["score", *DIMENSIONS]
    scores[numeric] = scores[numeric].astype(float)
    quarantined = query(
        "SELECT count(*) AS n FROM quality.quarantine WHERE snapshot_date = %s", (day,)
    )["n"].iloc[0]
    cols = st.columns(3)
    cols[0].metric("Nota média", f"{scores['score'].mean():.1f}".replace(".", ","))
    cols[1].metric("Instituições com alguma falha", number((scores["failures"] > 0).sum()))
    cols[2].metric("Registros em quarentena", number(quarantined))

    st.subheader("Falhas por regra")
    by_rule = query(
        """SELECT rule_id, description, dimension, severity, sum(evaluated) AS evaluated,
                  sum(failed) AS failed
           FROM quality.rule_results JOIN quality.rules USING (rule_id)
           WHERE snapshot_date = %s GROUP BY 1, 2, 3, 4 ORDER BY failed DESC, rule_id""",
        (day,),
    )
    by_rule["dimension"] = by_rule["dimension"].map(DIMENSIONS)
    by_rule["severity"] = by_rule["severity"].map({"ERROR": "Quarentena", "WARNING": "Reduz nota"})
    by_rule["rate"] = 100 * by_rule["failed"].astype(float) / by_rule["evaluated"].astype(float)
    table(
        by_rule,
        {
            "rule_id": "Regra",
            "description": "O que confere",
            "dimension": "Dimensão",
            "severity": "Efeito",
            "evaluated": "Avaliados",
            "failed": "Falhas",
            "rate": st.column_config.NumberColumn("% de falha", format="%.1f%%"),
        },
    )

    st.subheader("Nota por instituição")
    table(
        scores[["organisation_name", "score", *DIMENSIONS, "failures"]],
        {
            "organisation_name": "Instituição",
            "score": st.column_config.NumberColumn("Nota", format="%.1f"),
            **{
                key: st.column_config.NumberColumn(label, format="%.1f")
                for key, label in DIMENSIONS.items()
            },
            "failures": "Falhas",
        },
    )

    with_failures = scores[scores["failures"] > 0]
    if not with_failures.empty:
        st.subheader("Detalhe das falhas")
        names = with_failures.set_index("organisation_id")["organisation_name"]
        org = st.selectbox(
            "Instituição", names.index, format_func=lambda i: names[i] or "Sem instituição"
        )
        detail = query(
            """SELECT rule_id, description, record_key, observed_value
               FROM quality.issues JOIN quality.rules USING (rule_id)
               WHERE snapshot_date = %s AND organisation_id = %s ORDER BY 1, 3""",
            (day, org),
        )
        table(
            detail,
            {
                "rule_id": "Regra",
                "description": "O que confere",
                "record_key": "Registro",
                "observed_value": "Valor encontrado",
            },
        )

# ── Operação ─────────────────────────────────────────────────────────────────

with operation_tab:
    alerts = query("""SELECT snapshot_date, severity, message FROM monitoring.alerts
                      ORDER BY snapshot_date DESC, severity LIMIT 50""")
    st.subheader("Alertas")
    if alerts.empty:
        st.success("Nenhum alerta registrado.")
    else:
        alerts["severity"] = alerts["severity"].map({"CRITICAL": "Crítico", "WARNING": "Atenção"})
        table(
            alerts,
            {
                "snapshot_date": st.column_config.DateColumn("Data", format="DD/MM/YYYY"),
                "severity": "Gravidade",
                "message": "O que houve",
            },
        )

    runs = query("""SELECT snapshot_date, stage, status, duration_ms / 1000.0 AS seconds, rows_in,
                           rows_out, rows_quarantined, error
                    FROM monitoring.pipeline_runs ORDER BY started_at DESC LIMIT 200""")
    st.subheader("Últimas execuções")
    runs["seconds"] = runs["seconds"].astype(float)
    runs["status"] = runs["status"].map({"SUCCESS": "Concluída", "FAILED": "Falhou"})
    runs["stage"] = runs["stage"].map(
        {"ingest": "Coleta", "silver": "Prata", "load": "Carga", "gold": "Ouro"}
    )
    table(
        runs,
        {
            "snapshot_date": st.column_config.DateColumn("Dia dos dados", format="DD/MM/YYYY"),
            "stage": "Etapa",
            "status": "Situação",
            "seconds": st.column_config.NumberColumn("Duração (s)", format="%.2f"),
            "rows_in": "Entraram",
            "rows_out": "Saíram",
            "rows_quarantined": "Quarentena",
            "error": "Erro",
        },
    )
