@echo off
REM ==== Build locally and publish to GitHub Pages (docs\index.html) ====
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python run_pipeline.py --source rss || python run_pipeline.py --no-scrape
copy /y output\dashboard.html docs\index.html >nul
copy /y output\favicon.ico docs\favicon.ico >nul 2>nul
git add data\awards.json docs
git commit -m "Local dashboard refresh"
git push
pause
