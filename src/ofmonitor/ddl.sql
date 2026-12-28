-- Tabelas carregadas pelo Python. As camadas staging, history e gold são criadas pelo dbt.
CREATE SCHEMA IF NOT EXISTS silver;
CREATE SCHEMA IF NOT EXISTS quality;
CREATE SCHEMA IF NOT EXISTS monitoring;

CREATE TABLE IF NOT EXISTS silver.snapshots (
    snapshot_date  date PRIMARY KEY,
    collected_at   timestamptz NOT NULL,
    source         text        NOT NULL,
    origin         text        NOT NULL,
    sha256         text        NOT NULL,
    bytes          bigint      NOT NULL,
    organisations  integer     NOT NULL,
    rules_version  text
);
-- Versão das regras da prata carregada (item 2.3); nula se a prata é anterior ao controle
ALTER TABLE silver.snapshots ADD COLUMN IF NOT EXISTS rules_version text;

CREATE TABLE IF NOT EXISTS silver.institutions (
    snapshot_date          date NOT NULL REFERENCES silver.snapshots,
    organisation_id        text NOT NULL,
    organisation_name      text NOT NULL,
    legal_entity_name      text,
    cnpj                   text,
    status                 text,
    size                   text,
    city                   text,
    created_at             timestamptz,
    authorisation_servers  integer NOT NULL,
    country                text,
    PRIMARY KEY (snapshot_date, organisation_id)
);
-- Colunas novas (item 2.2): nulas nas partições gravadas antes delas
ALTER TABLE silver.institutions ADD COLUMN IF NOT EXISTS country text;

CREATE TABLE IF NOT EXISTS silver.authorisation_servers (
    snapshot_date            date NOT NULL REFERENCES silver.snapshots,
    authorisation_server_id  text NOT NULL,
    organisation_id          text NOT NULL,
    friendly_name            text,
    status                   text,
    issuer                   text,
    openid_discovery_uri     text,
    supports_ciba            boolean,
    supports_dcr             boolean,
    supports_redirect        boolean,
    created_at               timestamptz,
    api_resources            integer,
    PRIMARY KEY (snapshot_date, authorisation_server_id)
);
ALTER TABLE silver.authorisation_servers ADD COLUMN IF NOT EXISTS api_resources integer;

CREATE TABLE IF NOT EXISTS silver.api_resources (
    snapshot_date                  date NOT NULL REFERENCES silver.snapshots,
    api_resource_id                text NOT NULL,
    authorisation_server_id        text,
    organisation_id                text,
    api_family_type                text NOT NULL,
    api_version                    text NOT NULL,
    status                         text,
    family_complete                boolean,
    certification_status           text,
    certification_start_date       date,
    certification_expiration_date  date,
    certification_uri              text,
    endpoints                      integer NOT NULL,
    version_major                  integer NOT NULL,
    version_minor                  integer NOT NULL,
    version_patch                  integer NOT NULL,
    PRIMARY KEY (snapshot_date, api_resource_id)
);

CREATE TABLE IF NOT EXISTS silver.api_endpoints (
    snapshot_date     date NOT NULL REFERENCES silver.snapshots,
    api_discovery_id  text NOT NULL,
    api_resource_id   text,
    organisation_id   text,
    api_version       text,
    api_endpoint      text NOT NULL,
    PRIMARY KEY (snapshot_date, api_discovery_id)
);

CREATE TABLE IF NOT EXISTS quality.rules (
    rule_id       text PRIMARY KEY,
    source_table  text    NOT NULL,
    dimension     text    NOT NULL,
    severity      text    NOT NULL CHECK (severity IN ('ERROR', 'WARNING')),
    weight        integer NOT NULL CHECK (weight > 0),
    description   text    NOT NULL
);

CREATE TABLE IF NOT EXISTS quality.rule_results (
    snapshot_date    date    NOT NULL REFERENCES silver.snapshots,
    organisation_id  text    NOT NULL,
    rule_id          text    NOT NULL REFERENCES quality.rules,
    evaluated        integer NOT NULL,
    failed           integer NOT NULL,
    rules_version    text,
    PRIMARY KEY (snapshot_date, organisation_id, rule_id)
);
ALTER TABLE quality.rule_results ADD COLUMN IF NOT EXISTS rules_version text;

CREATE TABLE IF NOT EXISTS quality.issues (
    snapshot_date    date NOT NULL REFERENCES silver.snapshots,
    rule_id          text NOT NULL REFERENCES quality.rules,
    source_table     text NOT NULL,
    record_key       text NOT NULL,
    organisation_id  text NOT NULL,
    severity         text NOT NULL,
    observed_value   text
);
CREATE INDEX IF NOT EXISTS idx_issues_day_org ON quality.issues (snapshot_date, organisation_id);

CREATE TABLE IF NOT EXISTS quality.quarantine (
    snapshot_date    date    NOT NULL REFERENCES silver.snapshots,
    source_table     text    NOT NULL,
    record_index     integer NOT NULL,
    record_key       text    NOT NULL,
    organisation_id  text    NOT NULL,
    rule_ids         text    NOT NULL,
    payload          jsonb   NOT NULL,
    PRIMARY KEY (snapshot_date, source_table, record_index)
);

CREATE TABLE IF NOT EXISTS monitoring.pipeline_runs (
    run_id            text        NOT NULL,
    stage             text        NOT NULL,
    snapshot_date     date        NOT NULL,
    status            text        NOT NULL CHECK (status IN ('SUCCESS', 'FAILED')),
    started_at        timestamptz NOT NULL,
    duration_ms       bigint      NOT NULL,
    rows_in           bigint,
    rows_out          bigint,
    rows_quarantined  bigint,
    error             text
);
CREATE INDEX IF NOT EXISTS idx_runs_day ON monitoring.pipeline_runs (snapshot_date, stage);

CREATE TABLE IF NOT EXISTS monitoring.alerts (
    snapshot_date  date        NOT NULL,
    code           text        NOT NULL,
    severity       text        NOT NULL,
    message        text        NOT NULL,
    created_at     timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (snapshot_date, code)
);
