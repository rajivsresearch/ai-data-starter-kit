@echo off
REM Daily pipeline runner for Windows Task Scheduler.
REM Point the scheduled task's "Program/script" at this file.
REM Each run appends to logs\pipeline_YYYY-MM-DD.log.
cd /d "%~dp0"
if not exist logs mkdir logs
for /f %%I in ('powershell -NoProfile -Command "Get-Date -Format yyyy-MM-dd"') do set stamp=%%I
uv run python src\pipeline.py >> logs\pipeline_%stamp%.log 2>&1
