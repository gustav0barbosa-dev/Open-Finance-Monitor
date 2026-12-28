from datetime import date

import pytest

from ofmonitor.demo import make_cnpj, make_days
from ofmonitor.flatten import flatten
from ofmonitor.quality import evaluate, valid_cnpj, valid_https_url

DAY = date(2026, 12, 20)


@pytest.mark.parametrize(
    ("cnpj", "expected"),
    [
        ("09089356000118", True),  # exemplo publicado no próprio diretório
        ("12ABC34501DE35", True),  # exemplo do formato alfanumérico da Receita Federal
        ("12ABC34501DE36", False),
        ("09089356000119", False),
        ("00000000000000", False),
        ("0908935600011", False),
        ("", False),
        (None, False),
    ],
)
def test_cnpj(cnpj, expected):
    assert valid_cnpj(cnpj) is expected


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://api.banco.com.br/open-banking/x/v1/{id}", True),
        ("http://api.banco.com.br/x", False),
        ("https://localhost/x", False),
        ("https://api.banco.com.br/a b", False),
        ("https://[quebrada/x", False),
        ("Not Found", False),
        (None, False),
    ],
)
def test_https_url(url, expected):
    assert valid_https_url(url) is expected


def org(**overrides):
    api = {
        "ApiResourceId": "api-1", "ApiFamilyType": "accounts", "ApiVersion": "2.4.0",
        "Status": "Active", "CertificationStatus": "Self-Certified",
        "CertificationStartDate": "01/06/2026", "CertificationExpirationDate": "01/06/2027",
        "ApiCertificationUri": "https://cert.example/1.json",
        "ApiDiscoveryEndpoints": [
            {"ApiDiscoveryId": "e-1",
             "ApiEndpoint": "https://api.b.example/open-banking/accounts/v2/accounts"},
        ],
    }  # fmt: skip
    api.update(overrides)
    return {
        "OrganisationId": "org-1", "OrganisationName": "Banco", "LegalEntityName": "Banco S.A.",
        "Status": "Active", "RegistrationNumber": make_cnpj(1),
        "AuthorisationServers": [{
            "AuthorisationServerId": "srv-1", "CustomerFriendlyName": "Banco",
            "Issuer": "https://auth.b.example",
            "OpenIDDiscoveryDocument": "https://auth.b.example/.well-known", "ApiResources": [api],
        }],
    }  # fmt: skip


def failures(*orgs):
    return {i["rule_id"] for i in evaluate(flatten(list(orgs)), DAY).issues}


def test_clean_record_has_no_issues():
    assert failures(org()) == set()


@pytest.mark.parametrize(
    ("overrides", "rule"),
    [
        ({"ApiVersion": None}, "API-01"),
        ({"ApiVersion": "v2"}, "API-03"),
        ({"CertificationExpirationDate": "13/01/2126"}, "API-04"),
        ({"CertificationExpirationDate": "2027-06-01"}, "API-04"),
        ({"CertificationExpirationDate": "19/12/2026"}, "API-05"),
        ({"ApiDiscoveryEndpoints": []}, "API-06"),
        ({"ApiCertificationUri": "Not Found"}, "API-07"),
        ({"ApiVersion": "3.0.0"}, "END-04"),
    ],
)
def test_each_defect_triggers_its_rule_only(overrides, rule):
    assert failures(org(**overrides)) == {rule}


def test_certification_is_valid_on_its_last_day():
    assert failures(org(CertificationExpirationDate="20/12/2026")) == set()


def test_deprecated_api_is_not_charged_for_expiration():
    assert (
        failures(org(CertificationStatus="Deprecated", CertificationExpirationDate="01/12/2026"))
        == set()
    )


# Casos reais da coleta de 23/12/2026 (item 2.1)


def test_foreign_institution_is_not_charged_for_cnpj():
    # Country = UK e registro britânico com zeros à esquerda, que não é CNPJ
    foreign = {**org(), "Country": "UK", "RegistrationNumber": "00000010742851"}
    assert failures(foreign) == set()


@pytest.mark.parametrize("country", ["BR", None])
def test_brazilian_or_unknown_country_still_checks_cnpj(country):
    assert failures({**org(), "Country": country, "RegistrationNumber": "00000010742851"}) == {
        "INS-03"
    }


def test_server_without_apis_needs_no_discovery_document():
    # Servidor ativo, sem nenhuma API cadastrada, sem Issuer nem documento de descoberta
    data = org()
    data["AuthorisationServers"][0].update(
        Issuer=None, OpenIDDiscoveryDocument=None, ApiResources=[]
    )
    assert failures(data) == set()


def test_server_with_apis_still_needs_discovery_document():
    data = org()
    data["AuthorisationServers"][0]["OpenIDDiscoveryDocument"] = None
    assert failures(data) == {"SRV-03"}


def test_rejected_certification_is_not_charged_for_expiration_or_evidence():
    rejected = org(
        CertificationStatus="Rejected",
        CertificationExpirationDate="01/12/2026",
        ApiCertificationUri=None,
    )
    assert failures(rejected) == set()


def test_expired_self_certification_is_still_charged():
    # Defeito real: autocertificação de 1 ano não renovada (03/11/2025 a 03/11/2026)
    expired = org(CertificationStartDate="03/11/2025", CertificationExpirationDate="03/11/2026")
    assert failures(expired) == {"API-05"}


def test_warning_stays_and_error_goes_to_quarantine():
    report = evaluate(flatten([{**org(), "RegistrationNumber": "123"}]), DAY)
    assert len(report.valid["institutions"]) == 1
    report = evaluate(flatten([org(ApiVersion="v2")]), DAY)
    assert report.valid["api_resources"] == []
    assert [q["rule_ids"] for q in report.quarantine] == ["API-03"]


def test_duplicates_keep_the_first_record():
    report = evaluate(flatten([org(), org()]), DAY)
    assert {t: len(rows) for t, rows in report.valid.items()} == dict.fromkeys(report.valid, 1)
    assert len(report.quarantine) == 4


def test_no_record_is_lost():
    for day, payload in make_days(8, end=DAY):
        tables = flatten(payload)
        report = evaluate(tables, day)
        total = sum(map(len, tables.values()))
        assert total == sum(map(len, report.valid.values())) + len(report.quarantine)
