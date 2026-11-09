"""Setup check + mini demo: CSV -> Parquet -> DuckDB query.

Run from the project folder:
    uv run python src/test_setup.py
"""
import importlib
import io
import sys
from pathlib import Path

FAILURES = []


def check_package(label, module_name):
    """Import one package and report OK/FAIL without crashing the script."""
    try:
        mod = importlib.import_module(module_name)
        print(f"  OK   {label} ({getattr(mod, '__version__', 'installed')})")
        return mod
    except Exception as exc:  # noqa: BLE001
        FAILURES.append(label)
        print(f"  FAIL {label}: {exc}")
        return None


def main() -> int:
    print("Checking packages...")
    check_package("numpy", "numpy")
    pd = check_package("pandas", "pandas")
    check_package("polars", "polars")
    check_package("pyarrow (Parquet support)", "pyarrow")
    duckdb = check_package("duckdb", "duckdb")
    check_package("scikit-learn", "sklearn")
    check_package("matplotlib", "matplotlib")

    if pd is not None and duckdb is not None:
        print("\nDemo: CSV -> Parquet -> DuckDB SQL query")
        csv_text = (
            "model,provider,input_per_1m,output_per_1m\n"
            "model-a,provider-x,0.50,1.50\n"
            "model-b,provider-y,0.25,0.75\n"
            "model-c,provider-x,2.00,6.00\n"
        )
        df = pd.read_csv(io.StringIO(csv_text))

        out_dir = Path(__file__).resolve().parent.parent / "data" / "parquet"
        out_dir.mkdir(parents=True, exist_ok=True)
        parquet_path = out_dir / "demo_models.parquet"
        try:
            df.to_parquet(parquet_path)
            print(f"  Wrote {parquet_path.name} ({parquet_path.stat().st_size} bytes)")

            result = duckdb.sql(
                f"""
                SELECT provider,
                       COUNT(*) AS models,
                       ROUND(AVG(output_per_1m), 2) AS avg_output_per_1m
                FROM read_parquet('{parquet_path.as_posix()}')
                GROUP BY provider
                ORDER BY avg_output_per_1m
                """
            ).fetchall()
            for row in result:
                print(f"  {row[0]}: {row[1]} model(s), avg output ${row[2]}/1M tokens")
        except Exception as exc:  # noqa: BLE001
            FAILURES.append("parquet demo")
            print(f"  FAIL parquet demo: {exc}")
    else:
        print("\nDemo skipped: pandas and duckdb are both needed for it.")

    if FAILURES:
        print(f"\n{len(FAILURES)} check(s) failed: {', '.join(FAILURES)}")
        print("Tip: run `uv sync` from the project folder to install everything.")
        return 1
    print("\nALL CHECKS PASSED - your setup is ready.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
