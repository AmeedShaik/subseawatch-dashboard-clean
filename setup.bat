@echo off
REM ==== SUBSEAWATCH one-time local setup (Windows) ====
cd /d "%~dp0"
where py >nul 2>nul || (echo Python launcher "py" not found. Install Python 3.10+ from python.org & pause & exit /b 1)
if not exist .venv py -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
set /p STEALTH=Install Scrapling stealth browser (for primary newsrooms)? [y/N]:
if /i "%STEALTH%"=="y" (
  python -m pip install "scrapling[fetchers]"
  scrapling install
)
python test_pipeline.py
echo Setup complete. Use run_dashboard.bat next.
pause
