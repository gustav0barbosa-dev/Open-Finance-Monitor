"""Pipeline completo com PostgreSQL e dbt, conferido contra as mudanças plantadas na demo."""

from datetime import date, timedelta

import psycopg
import pytest

from ofmonitor.cli import main
from ofmonitor.demo import write_demo
from ofmonitor.quality import RULES_VERSION

pytestmark = pytest.mark.integration
END = date(2026, 12, 20)
DAY0 = END - timedelta(days=7)


@pytest.fixture
def query(db_settings, monkeypatch):
    monkeypatch.setenv("LAKE_URI", db_settings.lake_uri)

    def run(statement):
        with psycopg.connect(**db_settings.pg_dsn) as conn:
            return conn.execute(statement).fetchall()

    return run


def run_day(path, *extra):
    return main(["run", "--date", path.stem, "--file", str(path), "--source", "demo", *extra])


def test_full_pipeline(query, tmp_path):
    files = write_demo(tmp_path / "demo", 8, END)
    for path in files[:-1]:
        assert run_day(path, "--skip-gold") == 0
    assert run_day(files[-1]) == 0

    # Item 2.3: todos os dias carregados com a mesma versão das regras
    assert query("SELECT DISTINCT rules_version FROM silver.snapshots") == [(RULES_VERSION,)]

    changes = query("""SELECT snapshot_date, change_type, right(organisation_name, 2),
                              previous_versions, versions
                       FROM gold.fct_ecosystem_changes ORDER BY 1""")
    assert changes == [
        (DAY0 + timedelta(days=2), "INSTITUICAO_ENTROU", "41", None, None),
        (DAY0 + timedelta(days=3), "VERSAO_ALTERADA", "03", "2.1.0", "2.4.0"),
        (DAY0 + timedelta(days=5), "API_REMOVIDA", "05", "4.0.0", None),
        (DAY0 + timedelta(days=6), "INSTITUICAO_SAIU", "02", None, None),
    ]

    below_100 = query("""SELECT right(organisation_name, 2) FROM gold.fct_quality_score
                         WHERE score < 100 AND snapshot_date = '2026-12-20' ORDER BY 1""")
    assert [r[0] for r in below_100] == ["06", "07", "08", "09", "10", "11"]

    # Rodar o mesmo dia de novo não duplica nada
    before = query("SELECT count(*) FROM silver.api_resources")
    assert run_day(files[-1], "--skip-gold") == 0
    assert query("SELECT count(*) FROM silver.api_resources") == before


def test_failure_is_recorded_and_alerted(query, tmp_path):
    files = write_demo(tmp_path / "demo", 8, END)
    assert run_day(files[0], "--skip-gold") == 0
    files[1].write_text("[{}]")
    assert run_day(files[1], "--skip-gold") == 1
    alerts = {r[0] for r in query("SELECT code FROM monitoring.alerts")}
    assert alerts == {"STAGE_FAILED_SILVER", "NO_SNAPSHOT"}


def test_real_and_demo_data_do_not_mix(query, tmp_path):
    files = write_demo(tmp_path / "demo", 8, END)
    assert run_day(files[0], "--skip-gold") == 0
    args = ["run", "--date", files[1].stem, "--file", str(files[1]), "--skip-gold"]
    assert main(args) == 1
    assert query("SELECT DISTINCT source FROM silver.snapshots") == [("demo",)]
