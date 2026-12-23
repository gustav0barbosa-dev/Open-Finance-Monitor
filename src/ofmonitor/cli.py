"""Linha de comando: ofm <etapa> [--date AAAA-MM-DD]."""

import argparse
import logging
import sys
from datetime import date
from pathlib import Path

from .config import Settings, today
from .demo import write_demo
from .gold import build_gold
from .ingest import ingest
from .lake import S3Lake, get_lake
from .logs import setup_logging
from .monitoring import new_run_id, run_alerts, track
from .silver import build_silver
from .warehouse import init_db, load

log = logging.getLogger("ofmonitor")


def _ingest(settings: Settings, args, metrics: dict) -> None:
    manifest = ingest(get_lake(settings), settings, args.date, args.file, args.source, args.force)
    metrics["rows_out"] = manifest["organisations"]


def _silver(settings: Settings, args, metrics: dict) -> None:
    metrics.update(build_silver(get_lake(settings), settings, args.date, args.allow_drop))


def _load(settings: Settings, args, metrics: dict) -> None:
    metrics.update(load(get_lake(settings), settings, args.date))


def _gold(settings: Settings, args, metrics: dict) -> None:
    metrics.update(build_gold(settings))


STAGES = {"ingest": _ingest, "silver": _silver, "load": _load, "gold": _gold}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ofm", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="cria as tabelas e, no MinIO, o bucket")

    demo = commands.add_parser("demo-data", help="gera dias fictícios para testar sem internet")
    demo.add_argument("--days", type=int, default=14)
    demo.add_argument("--out", type=Path, default=Path("data/demo"))

    for name, text in {
        "ingest": "baixa o diretório e grava o bronze",
        "silver": "valida e grava a prata",
        "load": "carrega a prata no PostgreSQL",
        "gold": "roda o dbt",
        "alerts": "avalia os alertas do dia",
        "run": "roda todas as etapas",
    }.items():
        cmd = commands.add_parser(name, help=text)
        cmd.add_argument("--date", type=date.fromisoformat, default=today())
        cmd.add_argument("--file", type=Path, help="usa um JSON local em vez de baixar")
        cmd.add_argument("--source", default="directory", choices=["directory", "demo"])
        cmd.add_argument("--force", action="store_true", help="coleta de novo no mesmo dia")
        cmd.add_argument("--allow-drop", action="store_true",
                         help="aceita queda brusca já conferida")  # fmt: skip
        cmd.add_argument("--skip-gold", action="store_true", help="não roda o dbt (só em 'run')")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    setup_logging()
    settings = Settings()

    if args.command == "demo-data":
        for path in write_demo(args.out, args.days):
            print(path)
        return 0
    if args.command == "init":
        init_db(settings)
        lake = get_lake(settings)
        # Na AWS o bucket é criado à parte, com as próprias regras de acesso
        if isinstance(lake, S3Lake) and settings.s3_endpoint_url:
            lake.ensure_bucket()
        return 0
    if args.command == "alerts":
        return 1 if any(a["severity"] == "CRITICAL" for a in run_alerts(settings, args.date)) else 0

    stages = list(STAGES) if args.command == "run" else [args.command]
    if args.skip_gold:
        stages = [s for s in stages if s != "gold"]
    run_id = new_run_id()
    failed = False
    if args.command == "run":
        init_db(settings)
    try:
        for stage in stages:
            with track(settings, stage, args.date, run_id) as metrics:
                STAGES[stage](settings, args, metrics)
    except Exception:
        log.exception("pipeline interrompido", extra={"snapshot_date": args.date})
        failed = True
    if args.command == "run":
        run_alerts(settings, args.date)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
