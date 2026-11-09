"""Daily ingestion: OpenRouter model/pricing catalogue.

Pipeline shape (bronze -> silver):
  1. GET https://openrouter.ai/api/v1/models   (public, no API key needed)
  2. Save the raw JSON response untouched to  data/raw/    (bronze)
  3. Flatten to one row per model, convert per-token prices to $ per 1M
     tokens, and save a dated Parquet snapshot to data/parquet/  (silver)

Run from the project folder:
    uv run python src/ingest_openrouter.py
Run it daily and the snapshots accumulate into a price-history dataset.
"""
import json
from datetime import date
from pathlib import Path

import pandas as pd
import requests

API_URL = "https://openrouter.ai/api/v1/models"
ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    today = date.today().isoformat()
    print(f"Fetching {API_URL} ...")
    resp = requests.get(API_URL, timeout=60)
    resp.raise_for_status()
    payload = resp.json()

    # --- Bronze: raw response, exactly as received ---
    raw_path = ROOT / "data" / "raw" / f"openrouter_models_{today}.json"
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_text(json.dumps(payload), encoding="utf-8")
    print(f"Raw saved:      {raw_path.relative_to(ROOT)}")

    # --- Silver: clean table, one row per model ---
    rows = []
    for m in payload.get("data", []):
        pricing = m.get("pricing") or {}
        architecture = m.get("architecture") or {}
        name = m.get("name")
        company, delimiter, model_name = (name or "").partition(":")
        company_name = company.strip() or None if delimiter else None
        input_modality, modality_delimiter, output_modality = (
            architecture.get("modality") or ""
        ).partition("->")

        def per_1m(value):
            try:
                v = float(value)
            except (TypeError, ValueError):
                return None
            if v < 0:
                # OpenRouter uses -1 for variable / not-published pricing
                return None
            return round(v * 1_000_000, 4)

        rows.append(
            {
                "snapshot_date": today,
                "model_id": m.get("id"),
                "company_name": company_name,
                "model_name": model_name.strip() if delimiter else name,
                "input_modality": input_modality.strip() or None,
                "output_modality": output_modality.strip() or None
                if modality_delimiter
                else None,
                "context_length": m.get("context_length"),
                "input_usd_per_1m": per_1m(pricing.get("prompt")),
                "output_usd_per_1m": per_1m(pricing.get("completion")),
                "cache_read_usd_per_1m": per_1m(pricing.get("input_cache_read")),
                "cache_write_usd_per_1m": per_1m(pricing.get("input_cache_write")),
            }
        )

    df = pd.DataFrame(rows).sort_values("model_id").reset_index(drop=True)
    
    df = df[df["input_usd_per_1m"]>0]  # filter out models with no published input price
    df = df[df["company_name"].isna() == False]  # filter out models with no company name
    df = df[df["model_name"].isna() == False]  # filter out models with no model name

    
    parquet_path = ROOT / "data" / "parquet" / f"openrouter_models_{today}.parquet"
    parquet_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(parquet_path)
    print(f"Parquet saved:  {parquet_path.relative_to(ROOT)}")
    print(f"Models today:   {len(df)}")
    print("\nCheapest output prices today ($ per 1M tokens):")
    cheapest = df.dropna(subset=["output_usd_per_1m"]).nsmallest(5, "output_usd_per_1m")
    print(cheapest[["model_id", "input_usd_per_1m", "output_usd_per_1m"]].to_string(index=False))


if __name__ == "__main__":
    main()
