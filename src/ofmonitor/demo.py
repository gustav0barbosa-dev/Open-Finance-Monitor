"""Gera um ecossistema FICTÍCIO no mesmo formato do diretório real.

Serve para testar sem internet e para ver histórico já no primeiro dia. Os defeitos e as
mudanças são plantados em posições conhecidas, e os testes conferem se foram encontrados.
"""

import copy
import json
import random
import uuid
from datetime import date, timedelta
from pathlib import Path

from .config import today

FAMILIES = {
    # família: (versões da mais antiga para a mais nova, peso de adoção de cada uma)
    "accounts": (["2.1.0", "2.4.0"], [3, 7]),
    "credit-cards-accounts": (["2.1.0", "2.3.1"], [4, 6]),
    "consents": (["2.2.0", "3.1.0"], [2, 8]),
    "resources": (["2.1.0", "3.0.0"], [3, 7]),
    "customers-personal": (["2.1.0", "2.2.0"], [4, 6]),
    "loans": (["2.2.0", "2.3.0"], [4, 6]),
    "payments-consents": (["4.0.0", "5.0.0"], [2, 8]),
    "payments-pix": (["4.0.0", "5.0.0"], [2, 8]),
}
SIZES = ["S1", "S2", "S3/S4/S5"]
NAMESPACE = uuid.UUID("5d7c0f5e-0000-4000-8000-000000000000")


def _id(*parts) -> str:
    return str(uuid.uuid5(NAMESPACE, "/".join(map(str, parts))))


def make_cnpj(number: int) -> str:
    base = f"{number:08d}0001"
    for size in (12, 13):
        total = sum(int(c) * ((size - 1 - i) % 8 + 2) for i, c in enumerate(base))
        base += str(0 if total % 11 < 2 else 11 - total % 11)
    return base


def _api(host: str, server_id: str, family: str, version: str, start: date) -> dict:
    major = version.split(".")[0]
    return {
        "ApiResourceId": _id(server_id, family, version),
        "ApiFamilyID": _id("family", family),
        "ApiFamilyType": family,
        "ApiVersion": version,
        "FamilyComplete": True,
        "ApiCertificationUri": f"https://certificacao.example/{family}/{version}.json",
        "CertificationStatus": "Self-Certified",
        "CertificationStartDate": f"{start:%d/%m/%Y}",
        "CertificationExpirationDate": f"{start + timedelta(days=365):%d/%m/%Y}",
        "Status": "Active",
        "ApiDiscoveryEndpoints": [
            {
                "ApiDiscoveryId": _id(server_id, family, version, path),
                "ApiEndpoint": f"https://{host}/open-banking/{family}/v{major}/{path}",
            }
            for path in ("itens", "itens/{itemId}")
        ],
    }


def _institution(rng: random.Random, n: int, day0: date) -> dict:
    org_id, server_id = _id("org", n), _id("server", n)
    host = f"api.instituicao{n:02d}.example"
    families = [f for f in FAMILIES if rng.random() < 0.8] or ["accounts"]
    return {
        "OrganisationId": org_id,
        "Status": "Active",
        "OrganisationName": f"INSTITUICAO FICTICIA {n:02d}",
        "LegalEntityName": f"INSTITUICAO FICTICIA {n:02d} S.A.",
        "CreatedOn": "2021-01-12T14:22:06.929Z",
        "RegistrationNumber": make_cnpj(90_000_000 + n),
        "Size": rng.choices(SIZES, [2, 2, 6])[0],
        "City": "São Paulo",
        "AuthorisationServers": [{
            "AuthorisationServerId": server_id,
            "OrganisationId": org_id,
            "CustomerFriendlyName": f"Fictícia {n:02d}",
            "Issuer": f"https://auth.instituicao{n:02d}.example",
            "OpenIDDiscoveryDocument":
                f"https://auth.instituicao{n:02d}.example/.well-known/openid-configuration",
            "SupportsCiba": False,
            "SupportsDCR": True,
            "SupportsRedirect": True,
            "CreatedAt": "2021-06-01T12:00:00.000Z",
            "Status": "Active",
            "ApiResources": [
                _api(host, server_id, family, rng.choices(*FAMILIES[family])[0],
                     day0 - timedelta(days=rng.randint(20, 300)))
                for family in families
            ],
        }],
    }  # fmt: skip


def _apis(org: dict) -> list[dict]:
    return org["AuthorisationServers"][0]["ApiResources"]


def make_days(days: int = 14, institutions: int = 40, end: date | None = None):
    """Produz (data, payload) por dia, do mais antigo ao mais recente. Exige 8 dias ou mais."""
    if days < 8:
        raise ValueError("a demonstração precisa de ao menos 8 dias")
    end = end or today()
    day0 = end - timedelta(days=days - 1)
    rng = random.Random(42)
    base = [_institution(rng, n, day0) for n in range(1, institutions + 1)]
    for n in (3, 4, 5):  # garante que os casos plantados abaixo existam
        host, server = f"api.instituicao{n:02d}.example", _id("server", n)
        base[n - 1]["AuthorisationServers"][0]["ApiResources"] = [
            _api(host, server, "accounts", "2.1.0", day0 - timedelta(days=100)),
            _api(host, server, "payments-pix", "4.0.0", day0 - timedelta(days=100)),
        ]

    # Defeitos permanentes
    base[5]["RegistrationNumber"] = "12345678000100"  # INS-03: dígito verificador errado
    _apis(base[6])[0]["CertificationExpirationDate"] = "13/01/2126"  # API-04: 100 anos
    expired = _apis(base[7])[0]  # API-05: vencida
    expired["CertificationStartDate"] = f"{day0 - timedelta(days=400):%d/%m/%Y}"
    expired["CertificationExpirationDate"] = f"{day0 - timedelta(days=35):%d/%m/%Y}"
    _apis(base[8])[0]["ApiCertificationUri"] = "Not Found"  # API-07
    _apis(base[9])[0]["ApiDiscoveryEndpoints"][0]["ApiEndpoint"] = "http://sem-tls.example/x"
    _apis(base[10])[0]["ApiVersion"] = "v2"  # API-03: vai para a quarentena

    newcomer = _institution(rng, institutions + 1, day0)
    for i in range(days):
        payload = copy.deepcopy(base)
        if i >= 2:  # instituição 41 entra no dia 3
            payload.append(copy.deepcopy(newcomer))
        if i >= 3:  # instituição 3 atualiza accounts 2.1.0 → 2.4.0 no dia 4
            _apis(payload[2])[0] = _api("api.instituicao03.example", _id("server", 3), "accounts",
                                        "2.4.0", day0 + timedelta(days=3))  # fmt: skip
        if i == 4:  # versão ilegível por um dia: quarentena, e não uma saída
            _apis(payload[3])[0]["ApiVersion"] = "2.1"
        if i >= 5:  # instituição 5 retira payments-pix no dia 6
            del _apis(payload[4])[1]
        if i >= 6:  # instituição 2 sai no dia 7
            del payload[1]
        yield day0 + timedelta(days=i), payload


def write_demo(out: Path, days: int, end: date | None = None) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for day, payload in make_days(days, end=end):
        path = out / f"{day:%Y-%m-%d}.json"
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        paths.append(path)
    return paths
