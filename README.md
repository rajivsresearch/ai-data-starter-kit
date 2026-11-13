# AI Data Project — Starter Kit

A complete from-scratch Python data analysis setup using **uv** (no Anaconda needed).
Assumes Windows 11 + PowerShell. Mac/Linux differences are noted where they matter.
Total setup time: ~15–20 minutes.

---

## Step 1 — Install uv

uv is the only tool you install globally. It manages Python itself, project
environments, and packages — you do **not** need Python pre-installed.

Open **PowerShell** and run ONE of these:

```powershell
# Option A — official installer
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# Option B — via winget (if Option A is blocked by policy)
winget install --id=astral-sh.uv -e
```

Close and reopen PowerShell, then verify:

```powershell
uv --version
```

> Mac/Linux install: `curl -LsSf https://astral.sh/uv/install.sh | sh`

If you already have Anaconda or another Python, leave it alone — uv uses its
own Python installs and does not conflict. If your prompt shows `(base)`,
run `conda deactivate` or turn off auto-activation:
`conda config --set auto_activate_base false`

## Step 2 — Install VS Code (your editor + notebook home)

1. Download from https://code.visualstudio.com and install.
2. Inside VS Code, open Extensions and install: **Python** (Microsoft) and **Jupyter** (Microsoft).

You can also run everything from PowerShell/JupyterLab if you prefer.

## Step 3 — Create the project

Unzip this starter kit somewhere sensible, e.g. `C:\Users\you\projects\ai-data`,
then in PowerShell:

```powershell
cd C:\Users\you\projects\ai-data\ai-data-starter-kit
uv sync
```

`uv sync` reads `pyproject.toml` in this kit, installs the right Python (3.12)
and every package in the list, and creates the project environment in `.venv`.
The first run downloads things; later runs are near-instant thanks to the
lockfile (`uv.lock` is created on first sync — keep it, it makes your setup
reproducible on any machine).

> Creating your OWN new project later is just: `uv init my-project`, then
> `uv add pandas ...` for each package you want.

## Step 4 — Verify your setup

```powershell
uv run python src/test_setup.py
```

This checks every package imports, then demos the full loop from our earlier
discussion: tiny CSV → Parquet → a DuckDB SQL query over the Parquet file.
You should see `ALL CHECKS PASSED` at the end.

## Step 5 — Run your first real pipeline

```powershell
uv run python src/ingest_openrouter.py
```

This pulls today's LLM model/pricing catalogue from the OpenRouter public API
(no key needed), saves the raw JSON untouched to `data/raw/` (your bronze
layer), and writes a cleaned Parquet snapshot to `data/parquet/` (your silver
layer) — one row per model, with per-token prices converted to $ per 1M tokens.

Run it daily and the snapshots accumulate into a price-history dataset.

## Step 5c — Load the snapshots into a table (gold layer)

```powershell
uv run python src/load_to_duckdb.py
```

This reads every Parquet snapshot in `data/parquet/` and (re)builds the
`openrouter_prices` table in `data/warehouse.duckdb` — one DuckDB file is
your whole warehouse. It also creates a `latest_prices` view that always
points at the newest snapshot date. Re-running never duplicates rows: the
table is rebuilt from scratch each time (at ~21 KB per daily snapshot this
stays instant for years).

Query it any time:

```powershell
uv run python -c "
import duckdb
con = duckdb.connect('data/warehouse.duckdb')
print(con.execute('SELECT snapshot_date, count(*) AS models FROM openrouter_prices GROUP BY 1 ORDER BY 1').fetchall())
"
```

## Step 5d — Run the whole pipeline daily (download → clean → table)

`src/pipeline.py` runs the pricing and rankings ingesters, updates the
`Openrouter_Rankings` DuckDB table with the `load_rankings` dbt model, then
runs Step 5c. It fails loudly if any stage breaks. The rankings ingester
requires `OPENROUTER_API_KEY` in the project `.env` file (see Step 5b). Run
it once by hand to check it works:

```powershell
uv run python src/pipeline.py
```

Then schedule it daily:

**Windows (Task Scheduler):**
1. Open Task Scheduler → Create Basic Task → name it "OpenRouter daily pipeline".
2. Trigger: Daily, 8:00 AM. Action: Start a program.
3. Program/script: browse to `run_daily.bat` in the project folder.
   ("Start in" can be left empty — the .bat finds its own folder.)
4. Finish. Each run appends to `logs\pipeline_YYYY-MM-DD.log` — check
   there first if a morning run looks wrong.

**Mac/Linux (cron):**
```bash
chmod +x run_daily.sh
crontab -e
# add this line (adjust the path):
0 8 * * * /path/to/ai-data-starter-kit/run_daily.sh
```

If your PC is off at 8 AM, the run is simply skipped that day — the next
run picks up with the current date, no catch-up needed. The raw JSON
bronze files mean you can always re-run the clean + load steps for any
past date without re-downloading.

## Step 5b — Backfill historic data (usage history only)

**Pricing has no history endpoint.** OpenRouter's `/models` API returns
today's prices only, so there is no ready-made daily price-history file.
Your own snapshots (from Oct 23 onward) are the start of your price
archive. To reconstruct earlier *list* prices, check out past commits of
LiteLLM's versioned `model_prices_and_context_window.json` on GitHub
(dataset #3 in the database) — those are provider list prices, not
OpenRouter route prices, so they won't match your snapshots exactly.
Artificial Analysis (dataset #4) also tracks price history for major
models, and the Wayback Machine has archived snapshots of
openrouter.ai/models (messy to scrape into a table).

**Usage history does exist — back to Jan 2025.** The rankings endpoint
keeps history, and `src/ingest_openrouter_rankings.py` pulls it:

```powershell
# one-off setup: get a free key at https://openrouter.ai/keys,
# then put it in a .env file in the project folder:
#     OPENROUTER_API_KEY=sk-or-...

# backfill the whole of 2025 in one call (max 366 days per call)
uv run python src\ingest_openrouter_rankings.py --start-date 2025-01-01 --end-date 2025-12-31

# or just the last 30 completed days (the default)
uv run python src\ingest_openrouter_rankings.py
```

It saves the raw JSON to `data/raw/` and a cleaned Parquet file
(`openrouter_rankings_<start>_<end>.parquet`) to `data/parquet/` — one row
per (date, model) with prompt/completion/total tokens for the top 50
models per day plus an aggregated `other` row. Join it to the pricing
snapshots on model + date for the tokens × price view. The data is
CC BY 4.0 — cite "Source: OpenRouter (openrouter.ai/rankings)" if you
republish it.

## Step 6 — Start analysing

```powershell
uv run jupyter lab
```

Then open `notebooks/01_first_analysis.ipynb`. It loads the Parquet snapshot
and finds the cheapest models per 1M output tokens.

## Step 7 — Run the Streamlit dashboard

```powershell
uv run streamlit run app.py
```

Open the address it prints (usually http://localhost:8501). The dashboard
(`app.py`) reads every Parquet snapshot in `data/parquet/` and shows:
cheapest models by output price, free-model count, median output price, and
— once you have more than one day's snapshot — the price history over time.
Filters in the sidebar: snapshot date, model-name search, free-only, and
minimum context length.

Tip: if you sync your Google Drive "Openrouter" folder to your PC, you can
point the dashboard at it instead — change the `DATA_DIR` line at the top
of `app.py` to the synced folder path, and it reads the snapshots from Drive.

To stop the dashboard, press Ctrl+C in the PowerShell window.

---

## Daily workflow cheat sheet

| Task | Command |
|---|---|
| Run a script | `uv run python src\ingest_openrouter.py` |
| Run the full daily pipeline | `uv run python src\pipeline.py` |
| Rebuild the DuckDB table | `uv run python src\load_to_duckdb.py` |
| Backfill usage history | `uv run python src\ingest_openrouter_rankings.py --start-date 2025-01-01 --end-date 2025-12-31` |
| Start notebooks | `uv run jupyter lab` |
| Start the dashboard | `uv run streamlit run app.py` |
| Add a package | `uv add plotly` (name of any package) |
| Recreate this exact setup on a new PC | copy project folder → `uv sync` |
| Update all packages | `uv lock --upgrade` then `uv sync` |

You never need to "activate" the environment manually — `uv run` handles it.
(If you ever want to: `.venv\Scripts\activate` in PowerShell.)

## Project layout

```
ai-data-starter-kit/
├── app.py                  ← Streamlit dashboard (uv run streamlit run app.py)
├── pyproject.toml          ← project + package list (uv manages this)
├── run_daily.bat           ← daily runner for Windows Task Scheduler
├── run_daily.sh            ← daily runner for cron (Mac/Linux)
├── data/
│   ├── raw/                ← original files, exactly as downloaded (never edit)
│   ├── parquet/            ← cleaned working copies (what you analyse)
│   └── warehouse.duckdb    ← queryable table built from the Parquet files (git-ignored)
├── logs/                   ← one log file per pipeline run (git-ignored)
├── src/
│   ├── test_setup.py       ← run this first
│   ├── ingest_openrouter.py
│   ├── load_to_duckdb.py   ← Parquet → DuckDB table (gold layer)
│   ├── pipeline.py         ← runs ingest + load in order (this is what gets scheduled)
│   └── ingest_openrouter_rankings.py  ← usage history backfill (needs a free API key in .env)
├── notebooks/
│   └── 01_first_analysis.ipynb
└── outputs/                ← charts, reports, exports
```

## Troubleshooting

- **`uv` is not recognized** — close and reopen PowerShell (PATH refresh). Still stuck? Re-run the winget install.
- **Execution policy error on Option A** — use Option B (winget) instead.
- **A package fails to install** — check you're on Python 3.12 (`uv python list`); very new/old Python versions occasionally lag behind a package.
- **Jupyter doesn't see the project environment** — always launch it with `uv run jupyter lab` from the project folder.
