"""Transforma o JSON aninhado em quatro tabelas.

Só entram as colunas listadas aqui (allowlist). Se a fonte passar a publicar um
campo novo, inclusive de contato, ele fica no bronze e não se espalha pelo projeto.
"""

import re
from datetime import datetime

TABLES = {
    "institutions": [
        "organisation_id", "organisation_name", "legal_entity_name", "cnpj", "status",
        "size", "city", "created_at", "authorisation_servers", "country",
    ],
    "authorisation_servers": [
        "authorisation_server_id", "organisation_id", "friendly_name", "status", "issuer",
        "openid_discovery_uri", "supports_ciba", "supports_dcr", "supports_redirect", "created_at",
        "api_resources",
    ],
    "api_resources": [
        "api_resource_id", "authorisation_server_id", "organisation_id", "api_family_type",
        "api_version", "status", "family_complete", "certification_status",
        "certification_start_date", "certification_expiration_date", "certification_uri",
        "endpoints",
    ],
    "api_endpoints": [
        "api_discovery_id", "api_resource_id", "organisation_id", "api_version", "api_endpoint",
    ],
}  # fmt: skip

PRIMARY_KEY = {
    "institutions": "organisation_id",
    "authorisation_servers": "authorisation_server_id",
    "api_resources": "api_resource_id",
    "api_endpoints": "api_discovery_id",
}


def text(value) -> str | None:
    """Texto sem espaços nas pontas; vazio vira None."""
    if value is None:
        return None
    return str(value).strip() or None


def clean_cnpj(value) -> str | None:
    value = text(value)
    return re.sub(r"[.\-/\s]", "", value).upper() if value else None


def parse_br_date(value) -> datetime | None:
    """O diretório publica datas de certificação em DD/MM/AAAA."""
    try:
        return datetime.strptime(value or "", "%d/%m/%Y")
    except ValueError:
        return None


def flatten(payload: list[dict]) -> dict[str, list[dict]]:
    tables: dict[str, list[dict]] = {name: [] for name in TABLES}

    for org in payload:
        org_id = text(org.get("OrganisationId"))
        servers = org.get("AuthorisationServers") or []
        tables["institutions"].append(
            {
                "organisation_id": org_id,
                "organisation_name": text(org.get("OrganisationName")),
                "legal_entity_name": text(org.get("LegalEntityName")),
                "cnpj": clean_cnpj(org.get("RegistrationNumber")),
                "status": text(org.get("Status")),
                "size": text(org.get("Size")),
                "city": text(org.get("City")),
                "created_at": text(org.get("CreatedOn")),
                "authorisation_servers": len(servers),
                "country": text(org.get("Country")),
            }
        )
        for server in servers:
            server_id = text(server.get("AuthorisationServerId"))
            tables["authorisation_servers"].append(
                {
                    "authorisation_server_id": server_id,
                    "organisation_id": org_id,
                    "friendly_name": text(server.get("CustomerFriendlyName")),
                    "status": text(server.get("Status")),
                    "issuer": text(server.get("Issuer")),
                    "openid_discovery_uri": text(server.get("OpenIDDiscoveryDocument")),
                    "supports_ciba": server.get("SupportsCiba"),
                    "supports_dcr": server.get("SupportsDCR"),
                    "supports_redirect": server.get("SupportsRedirect"),
                    "created_at": text(server.get("CreatedAt")),
                    "api_resources": len(server.get("ApiResources") or []),
                }
            )
            for api in server.get("ApiResources") or []:
                api_id = text(api.get("ApiResourceId"))
                version = text(api.get("ApiVersion"))
                endpoints = api.get("ApiDiscoveryEndpoints") or []
                tables["api_resources"].append(
                    {
                        "api_resource_id": api_id,
                        "authorisation_server_id": server_id,
                        "organisation_id": org_id,
                        "api_family_type": text(api.get("ApiFamilyType")),
                        "api_version": version,
                        "status": text(api.get("Status")),
                        "family_complete": api.get("FamilyComplete"),
                        "certification_status": text(api.get("CertificationStatus")),
                        # Ficam como texto até a checagem de qualidade avaliar o valor original
                        "certification_start_date": text(api.get("CertificationStartDate")),
                        "certification_expiration_date": text(
                            api.get("CertificationExpirationDate")
                        ),
                        "certification_uri": text(api.get("ApiCertificationUri")),
                        "endpoints": len(endpoints),
                    }
                )
                for endpoint in endpoints:
                    tables["api_endpoints"].append(
                        {
                            "api_discovery_id": text(endpoint.get("ApiDiscoveryId")),
                            "api_resource_id": api_id,
                            "organisation_id": org_id,
                            "api_version": version,
                            "api_endpoint": text(endpoint.get("ApiEndpoint")),
                        }
                    )
    return tables
