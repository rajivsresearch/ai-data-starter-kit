#!/usr/bin/env bash
# Daily pipeline runner for cron (Mac/Linux).
# Make executable once:  chmod +x run_daily.sh
# Example crontab entry (runs daily at 08:00):
#   0 8 * * * /path/to/ai-data-starter-kit/run_daily.sh
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p logs
STAMP=$(date +%F)
# `uv` is expected on PATH; otherwise replace with .venv/bin/python src/pipeline.py
uv run python src/pipeline.py >> "logs/pipeline_${STAMP}.log" 2>&1
