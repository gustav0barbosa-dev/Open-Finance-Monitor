"""Motor de qualidade: regras declaradas em lista, quarentena e contagem por instituição.

Cada checagem devolve True (passou), False (falhou) ou None (não se aplica).
  ERROR   o registro não pode ser usado: vai para a quarentena
  WARNING o registro continua na base, mas a falha reduz a nota da instituição
"""

import json
import re
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from urllib.parse import urlsplit

from .flatten import PRIMARY_KEY, parse_br_date

ERROR, WARNING = "ERROR", "WARNING"
# Versão das regras, gravada com cada partição da prata. Suba o número sempre que uma mudança
# puder alterar o resultado de algum dia, e reprocesse o histórico com `ofm silver` e `ofm load`.
#   1  regras originais (item 0.3)
#   2  INS-03 só para país BR, SRV-03 só com APIs, Rejected fora de API-05 e API-07 (item 2.2)
RULES_VERSION = "2"
VERSION = re.compile(r"\d+\.\d+\.\d+(-[0-9A-Za-z.]+)?")
URL_MAJOR = re.compile(r"/open-banking/[^/]+/v(\d+)(?:/|$)")
MAX_CERTIFICATION_YEARS = 5
# Certificação que não vale mais: datas e evidência não se aplicam
INACTIVE_CERTIFICATION = (None, "Deprecated", "Rejected")
UNKNOWN_ORG = "(sem instituição)"


@dataclass
class Context:
    day: date
    seen: dict[str, set] = field(default_factory=lambda: defaultdict(set))


@dataclass(frozen=True)
class Rule:
    id: str
    table: str
    dimension: str
    severity: str
    weight: int
    description: str
    check: Callable[[dict, Context], bool | None]
    column: str


# ── Funções de validação ─────────────────────────────────────────────────────


def valid_cnpj(cnpj: str | None) -> bool:
    """Confere os dígitos verificadores, inclusive do CNPJ alfanumérico (2026).

    Cada caractere vale seu código ASCII menos 48: '0'-'9' valem 0-9 e 'A' vale 17.
    """
    if not cnpj or not re.fullmatch(r"[0-9A-Z]{12}\d{2}", cnpj) or len(set(cnpj)) == 1:
        return False
    values = [ord(char) - 48 for char in cnpj]
    for size in (12, 13):
        weights = [(size - 1 - i) % 8 + 2 for i in range(size)]
        rest = sum(v * w for v, w in zip(values, weights, strict=False)) % 11
        if values[size] != (0 if rest < 2 else 11 - rest):
            return False
    return True


def valid_https_url(url: str | None) -> bool:
    if not url or re.search(r"\s", url):
        return False
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
    except ValueError:
        return False
    return parts.scheme == "https" and "." in host


def _present(*columns: str):
    return lambda row, ctx: all(row[c] is not None for c in columns)


def _unique(table: str):
    def check(row: dict, ctx: Context) -> bool | None:
        key = row[PRIMARY_KEY[table]]
        if key is None:
            return None
        if key in ctx.seen[table]:
            return False
        ctx.seen[table].add(key)
        return True

    return check


def _brazilian_cnpj(row, ctx):
    # Instituição estrangeira não tem CNPJ (caso real: Country = UK com registro britânico).
    # Sem país informado, a regra continua valendo.
    if row["country"] not in (None, "BR"):
        return None
    return valid_cnpj(row["cnpj"])


def _server_discovery(row, ctx):
    # Servidor sem nenhuma API não tem o que descobrir: a regra não se aplica
    if row["api_resources"] == 0:
        return None
    return row["friendly_name"] is not None and row["openid_discovery_uri"] is not None


def _server_urls(row, ctx):
    urls = [u for u in (row["issuer"], row["openid_discovery_uri"]) if u]
    return all(map(valid_https_url, urls)) if urls else None


def _certification_dates(row, ctx):
    start, end = row["certification_start_date"], row["certification_expiration_date"]
    if start is None and end is None:
        return None
    start_date, end_date = parse_br_date(start), parse_br_date(end)
    if not start_date or not end_date or end_date < start_date:
        return False
    return (end_date - start_date).days <= MAX_CERTIFICATION_YEARS * 366


def _certification_current(row, ctx):
    end = parse_br_date(row["certification_expiration_date"])
    if end is None or row["certification_status"] in INACTIVE_CERTIFICATION:
        return None
    return end.date() >= ctx.day


def _certification_evidence(row, ctx):
    if row["certification_status"] in INACTIVE_CERTIFICATION:
        return None
    return valid_https_url(row["certification_uri"])


def _url_matches_version(row, ctx):
    match = URL_MAJOR.search(row["api_endpoint"] or "")
    if not match or not VERSION.fullmatch(row["api_version"] or ""):
        return None
    return match[1] == row["api_version"].split(".")[0]


# ── Catálogo ─────────────────────────────────────────────────────────────────

RULES = [
    Rule("INS-01", "institutions", "completude", ERROR, 3, "Tem identificador e nome",
         _present("organisation_id", "organisation_name"), "organisation_name"),
    Rule("INS-02", "institutions", "unicidade", ERROR, 3, "Identificador não se repete",
         _unique("institutions"), "organisation_id"),
    Rule("INS-03", "institutions", "validade", WARNING, 3,
         "CNPJ tem dígito verificador correto (só instituição brasileira)",
         _brazilian_cnpj, "cnpj"),
    Rule("INS-04", "institutions", "completude", WARNING, 1, "Tem razão social e status",
         _present("legal_entity_name", "status"), "legal_entity_name"),
    Rule("SRV-01", "authorisation_servers", "completude", ERROR, 3,
         "Tem identificador e instituição",
         _present("authorisation_server_id", "organisation_id"), "authorisation_server_id"),
    Rule("SRV-02", "authorisation_servers", "unicidade", ERROR, 3, "Identificador não se repete",
         _unique("authorisation_servers"), "authorisation_server_id"),
    Rule("SRV-03", "authorisation_servers", "completude", WARNING, 2,
         "Tem nome para o cliente e documento de descoberta OpenID (se publica APIs)",
         _server_discovery, "openid_discovery_uri"),
    Rule("SRV-04", "authorisation_servers", "validade", WARNING, 2,
         "Issuer e documento de descoberta são URLs https",
         _server_urls, "openid_discovery_uri"),
    Rule("API-01", "api_resources", "completude", ERROR, 3, "Tem identificador, família e versão",
         _present("api_resource_id", "api_family_type", "api_version"), "api_version"),
    Rule("API-02", "api_resources", "unicidade", ERROR, 3, "Identificador não se repete",
         _unique("api_resources"), "api_resource_id"),
    Rule("API-03", "api_resources", "validade", ERROR, 3, "Versão segue o formato 1.2.3",
         lambda row, ctx: None if row["api_version"] is None
         else bool(VERSION.fullmatch(row["api_version"])), "api_version"),
    Rule("API-04", "api_resources", "validade", WARNING, 2,
         f"Datas de certificação válidas, em ordem e de até {MAX_CERTIFICATION_YEARS} anos",
         _certification_dates, "certification_expiration_date"),
    Rule("API-05", "api_resources", "atualidade", WARNING, 3, "Certificação não está vencida",
         _certification_current, "certification_expiration_date"),
    Rule("API-06", "api_resources", "completude", WARNING, 2, "Publica ao menos um endpoint",
         lambda row, ctx: row["endpoints"] > 0, "endpoints"),
    Rule("API-07", "api_resources", "completude", WARNING, 1,
         "Tem link para a evidência de certificação", _certification_evidence, "certification_uri"),
    Rule("END-01", "api_endpoints", "completude", ERROR, 1, "Tem identificador e URL",
         _present("api_discovery_id", "api_endpoint"), "api_endpoint"),
    Rule("END-02", "api_endpoints", "unicidade", ERROR, 1, "Identificador não se repete",
         _unique("api_endpoints"), "api_discovery_id"),
    Rule("END-03", "api_endpoints", "validade", ERROR, 1, "URL é https e tem domínio",
         lambda row, ctx: None if row["api_endpoint"] is None
         else valid_https_url(row["api_endpoint"]), "api_endpoint"),
    Rule("END-04", "api_endpoints", "consistencia", WARNING, 1,
         "Versão na URL (/v2/) bate com a versão declarada", _url_matches_version, "api_endpoint"),
]  # fmt: skip


@dataclass
class QualityReport:
    valid: dict[str, list[dict]]
    quarantine: list[dict]
    issues: list[dict]
    results: list[dict]


def evaluate(tables: dict[str, list[dict]], day: date) -> QualityReport:
    ctx = Context(day)
    evaluated, failed = Counter(), Counter()
    valid: dict[str, list[dict]] = {}
    quarantine, issues = [], []

    for table, rows in tables.items():
        rules = [r for r in RULES if r.table == table]
        valid[table] = []
        for index, row in enumerate(rows):
            org = row["organisation_id"] or UNKNOWN_ORG
            key = row[PRIMARY_KEY[table]] or f"(linha {index})"
            errors = []
            for rule in rules:
                outcome = rule.check(row, ctx)
                if outcome is None:
                    continue
                evaluated[org, rule.id] += 1
                if outcome:
                    continue
                failed[org, rule.id] += 1
                value = row[rule.column]
                issues.append({
                    "rule_id": rule.id, "source_table": table, "record_key": key,
                    "organisation_id": org, "severity": rule.severity,
                    "observed_value": None if value is None else str(value)[:500],
                })  # fmt: skip
                if rule.severity == ERROR:
                    errors.append(rule.id)
            if errors:
                quarantine.append({
                    "source_table": table, "record_index": index, "record_key": key,
                    "organisation_id": org, "rule_ids": ",".join(errors),
                    "payload": json.dumps(row, ensure_ascii=False),
                })  # fmt: skip
            else:
                valid[table].append(row)

    results = [
        {"organisation_id": org, "rule_id": rule, "evaluated": n, "failed": failed[org, rule]}
        for (org, rule), n in sorted(evaluated.items())
    ]
    return QualityReport(valid, quarantine, issues, results)
