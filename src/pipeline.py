"""Daily pipeline: download -> clean -> load to tables.

Runs the stages in order and stops loudly on the first failure:
  1. src/ingest_openrouter.py  (bronze: raw JSON, silver: Parquet)
  2. src/ingest_openrouter_rankings.py (bronze: raw JSON, silver: Parquet)
  3. warehouse_dbt/models/load_rankings.sql (gold: DuckDB table `Openrouter_Rankings`)
  4. src/load_to_duckdb.py     (gold: DuckDB table `openrouter_prices`)

Run from the project folder:
    uv run python src/pipeline.py

Schedule it daily with run_daily.bat (Windows Task Scheduler)
or run_daily.sh (cron on Mac/Linux).
"""
import subprocess
import sys
import time
import traceback
from pathlib import Path

from ingest_openrouter import main as ingest_main
from ingest_openrouter_rankings import main as ingest_rankings_main
from load_to_duckdb import main as load_main

ROOT = Path(__file__).resolve().parent.parent


def load_rankings_model() -> None:
    subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; from dbt.cli.main import cli; "
            "sys.argv=['dbt', *sys.argv[1:]]; cli()",
            "run",
            "--select",
            "load_rankings",
            "rankings_view",
        ],
        cwd=ROOT / "warehouse_dbt",
        check=True,
    )


STAGES = [
    ("download + clean  (bronze/silver)", ingest_main),
    ("download rankings (bronze/silver)", ingest_rankings_main),
    ("load to DuckDB table (gold)    ", load_main),
    ("load rankings to DuckDB (dbt)  ", load_rankings_model),
]


def main() -> int:
    t0 = time.time()
    for name, fn in STAGES:
        print(f"\n=== {name} ===")
        try:
            fn()
        except SystemExit as e:
            # argparse-style exits: 0/None is fine, anything else fails the run
            if e.code not in (None, 0):
                print(f"FAILED: {name} (exit code {e.code})")
                return 1
        except Exception:
            print(f"FAILED: {name}")
            traceback.print_exc()
            return 1
    print(f"\nPipeline OK in {time.time() - t0:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
