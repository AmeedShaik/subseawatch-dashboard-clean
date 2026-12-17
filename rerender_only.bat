@echo off
REM ==== Re-render from data\awards.json (no scraping) and serve ====
cd /d "%~dp0"
call .venv\Scripts\activate.bat
start "" http://localhost:8000/dashboard.html
python run_pipeline.py --no-scrape --serve 8000
