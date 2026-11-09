"""Load cleaned Parquet snapshots into a DuckDB warehouse table (gold layer).

Reads every data/parquet/openrouter_models_*.parquet and (re)builds the
`openrouter_prices` table in data/warehouse.duckdb, plus a `latest_prices`
view that always points at the newest snapshot_date.

Idempotent: each run rebuilds the table from scratch, so re-running never
duplicates rows. At ~21 KB per daily snapshot this stays instant for years
of history.

Run from the project folder:
    uv run python src/load_to_duckdb.py

Query it afterwards, e.g.:
    uv run python -c "
    import duckdb
    con = duckdb.connect('data/warehouse.duckdb')
    print(con.execute('SELECT snapshot_date, count(*) AS models FROM openrouter_prices GROUP BY 1 ORDER BY 1').fetchall())
    "
"""
import argparse
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
TABLE = "openrouter_prices"


def load(data_dir: Path, db_path: Path) -> dict:
    files = sorted(data_dir.glob("openrouter_models_*.parquet"))
    if not files:
        raise SystemExit(
            f"No snapshots found in {data_dir} — run src/ingest_openrouter.py first."
        )
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path))
    try:
        file_list = ", ".join(repr(str(f)) for f in files)
        con.execute(
            f"CREATE OR REPLACE TABLE {TABLE} AS "
            f"SELECT * FROM read_parquet([{file_list}])"
        )
        con.execute(
            "CREATE OR REPLACE VIEW latest_prices AS "
            f"SELECT * FROM {TABLE} "
            f"WHERE snapshot_date = (SELECT max(snapshot_date) FROM {TABLE})"
        )
        n_rows, n_days = con.execute(
            f"SELECT count(*), count(DISTINCT snapshot_date) FROM {TABLE}"
        ).fetchone()
    finally:
        con.close()
    return {"files": len(files), "rows": n_rows, "days": n_days}


def main() -> None:
    p = argparse.ArgumentParser(description="Load Parquet snapshots into DuckDB.")
    p.add_argument("--data-dir", default=str(ROOT / "data" / "parquet"))
    p.add_argument("--db-path", default=str(ROOT / "data" / "warehouse.duckdb"))
    a = p.parse_args()
    stats = load(Path(a.data_dir), Path(a.db_path))
    print(f"Snapshots loaded: {stats['files']} files, {stats['days']} days")
    print(f"Table {TABLE}: {stats['rows']} rows -> {a.db_path}")
    print("View latest_prices always points at the newest snapshot_date.")


if __name__ == "__main__":
    main()
