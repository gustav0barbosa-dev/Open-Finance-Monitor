"""Ouro: executa o dbt (modelos, snapshots e testes) e resume o resultado."""

import json
import logging
import subprocess
from pathlib import Path

from .config import Settings

log = logging.getLogger(__name__)


class DbtError(RuntimeError):
    pass


def build_gold(settings: Settings) -> dict:
    env_args = ["--project-dir", settings.dbt_dir, "--profiles-dir", settings.dbt_dir]
    results_file = Path(settings.dbt_dir) / "target" / "run_results.json"
    results_file.unlink(missing_ok=True)
    process = subprocess.run(
        [settings.dbt_bin, "build", *env_args], capture_output=True, text=True, check=False
    )
    if not results_file.exists():
        raise DbtError((process.stdout + process.stderr)[-1500:])

    results = json.loads(results_file.read_text(encoding="utf-8"))["results"]
    bad = [r for r in results if r["status"] in ("error", "fail")]
    if bad or process.returncode:
        detail = "; ".join(f"{r['unique_id']}: {(r['message'] or '').strip()}" for r in bad)
        raise DbtError(detail or process.stdout[-1500:])
    log.info("dbt concluído", extra={"nodes": len(results)})
    return {"rows_out": None}
