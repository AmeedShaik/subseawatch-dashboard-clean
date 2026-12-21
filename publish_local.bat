@echo off
REM ==== Build locally and publish to GitHub Pages (docs\) ====
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python run_pipeline.py --source rss || python run_pipeline.py --no-scrape
copy /y output\dashboard.html docs\index.html >nul
copy /y output\analytics.html docs\analytics.html >nul
copy /y output\technology.html docs\technology.html >nul
copy /y output\bid-matrix.html docs\bid-matrix.html >nul
copy /y output\opportunities.html docs\opportunities.html >nul
copy /y output\help.html docs\help.html >nul
copy /y output\war-room.html docs\war-room.html >nul
copy /y output\favicon.ico docs\favicon.ico >nul 2>nul
git add data docs
git commit -m "Local dashboard refresh"
git push
pause
