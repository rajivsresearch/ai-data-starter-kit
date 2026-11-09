"""Daily ingestion: OpenRouter model token-usage rankings.

The usage half of "tokens x price = revenue per model" — pair this with
ingest_openrouter.py (pricing) to build an AI-token price/usage index.

Pipeline shape (bronze -> silver):
  1. GET https://openrouter.ai/api/v1/datasets/rankings-daily
        (needs an OpenRouter API key; top 50 models/day by token usage
         plus one aggregated `other` row per day)
  2. Save the raw JSON response untouched to  data/raw/    (bronze)
  3. Flatten to one row per (date, model) with token counts as integers
     and save to data/parquet/  (silver)

Setup (once): get a free API key at https://openrouter.ai/keys and put it in
a `.env` file in the project folder (python-dotenv is already installed):
    OPENROUTER_API_KEY=sk-or-...

Run from the project folder:
    uv run python src/ingest_openrouter_rankings.py
    uv run python src/ingest_openrouter_rankings.py --start-date 2026-11-01 --end-date 2026-10-22

Default window is the most recent 30 completed UTC days. Max window per call
is 366 days; the dataset starts 2025-01-01. Stacking multiple pulls? Dedupe on
(date, model_permaslug) — rows are keyed on that pair.

Licence: the rankings data is CC BY 4.0 — you may build on it commercially
with attribution. Cite: "Source: OpenRouter (openrouter.ai/rankings), as of
<timestamp>. Licensed under CC BY 4.0." The raw file already stores the
meta.as_of timestamp each pull.
"""
import argparse
import json
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv
import os

API_URL = "https://openrouter.ai/api/v1/datasets/rankings-daily"
ROOT = Path(__file__).resolve().parent.parent


def to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def parse_args() -> argparse.Namespace:
    yesterday = date.today() - timedelta(days=1)  # most recent completed UTC day
    default_start = (yesterday - timedelta(days=29)).isoformat()
    p = argparse.ArgumentParser(description="Pull OpenRouter daily token-usage rankings.")
    p.add_argument("--start-date", default=default_start, help="YYYY-MM-DD (UTC), default: 30 days ago")
    p.add_argument("--end-date", default=yesterday.isoformat(), help="YYYY-MM-DD (UTC), default: yesterday")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    load_dotenv(ROOT / ".env")
    api_key = os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        raise SystemExit(
            "OPENROUTER_API_KEY is not set.\n"
            "Get a free key at https://openrouter.ai/keys, then add it to a .env file\n"
            "in the project folder as:\n"
            "    OPENROUTER_API_KEY=sk-or-..."
        )

    params = {"start_date": args.start_date, "end_date": args.end_date}
    print(f"Fetching {API_URL}  ({args.start_date} -> {args.end_date}) ...")
    resp = requests.get(
        API_URL,
        headers={"Authorization": f"Bearer {api_key}"},
        params=params,
        timeout=60,
    )
    resp.raise_for_status()
    payload = resp.json()

    # --- Bronze: raw response, exactly as received ---
    raw_path = ROOT / "data" / "raw" / f"openrouter_rankings_daily_{args.start_date}_{args.end_date}.json"
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_text(json.dumps(payload), encoding="utf-8")
    print(f"Raw saved:      {raw_path.relative_to(ROOT)}")

    # --- Silver: clean table, one row per (date, model) ---
    meta = payload.get("meta") or {}
    as_of = meta.get("as_of")
    pulled_at = date.today().isoformat()
    rows = []
    for r in payload.get("data", []):
        is_other = r.get("model_permaslug") == "other"
        rows.append(
            {
                "snapshot_pulled_at": pulled_at,
                "meta_as_of": as_of,
                "date": r.get("date"),
                "model_permaslug": r.get("model_permaslug"),
                "is_other": is_other,
                "rank": None,  # assigned below
                "prompt_tokens": to_int(r.get("prompt_tokens")),
                "completion_tokens": to_int(r.get("completion_tokens")),
                "total_tokens": to_int(r.get("total_tokens")),
            }
        )

    df = pd.DataFrame(rows)
    if not df.empty:
        # Rank within each date by total tokens (desc); the aggregated
        # `other` row is pinned last in the source and gets no rank.
        df = df.sort_values(["date", "total_tokens"], ascending=[True, False]).reset_index(drop=True)
        real = ~df["is_other"]
        df.loc[real, "rank"] = df[real].groupby("date").cumcount() + 1
        df["rank"] = df["rank"].astype("Int64")
    parquet_path = ROOT / "data" / "parquet" / f"openrouter_rankings_{args.start_date}_{args.end_date}.parquet"
    parquet_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(parquet_path)
    print(f"Parquet saved:  {parquet_path.relative_to(ROOT)}")
    print(f"Rows:           {len(df)} across {df['date'].nunique() if not df.empty else 0} days")

    if not df.empty:
        latest = df["date"].max()
        print(f"\nTop 5 models by tokens on {latest}:")
        top = df[(df["date"] == latest) & (~df["is_other"])].nsmallest(5, "rank")
        print(top[["model_permaslug", "total_tokens"]].to_string(index=False))

    print(f"\nAttribution (required by CC BY 4.0 when republishing):")
    print(f"Source: OpenRouter (openrouter.ai/rankings), as of {as_of}. Licensed under CC BY 4.0.")


if __name__ == "__main__":
    main()
