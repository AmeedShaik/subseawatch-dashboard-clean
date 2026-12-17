@echo off
REM ==== Scrape -> classify -> store -> render -> serve on :8000 ====
cd /d "%~dp0"
if not exist .venv (echo Run setup.bat first. & pause & exit /b 1)
call .venv\Scripts\activate.bat
start "" http://localhost:8000/dashboard.html
python run_pipeline.py --source rss --serve 8000
