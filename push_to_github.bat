@echo off
REM ==== First push to GitHub. Double-click, or pass a different repo URL as argument 1 ====
cd /d "%~dp0"
set "REPO_URL=https://github.com/AmeedShaik/subseawatch-dashboard.git"
if not "%~1"=="" set "REPO_URL=%~1"
where git >nul 2>nul || (echo Git not found. Install from https://git-scm.com & pause & exit /b 1)
git config --global user.name  >nul 2>nul || git config --global user.name  "Ameed Hussain Shaik"
git config --global user.email >nul 2>nul || git config --global user.email "ameedhussain.shaik@technipfmc.com"
if not exist .git git init
git add .
git commit -m "Initial SUBSEAWATCH setup" || echo (Nothing new to commit)
git branch -M main
git remote remove origin 2>nul
git remote add origin "%REPO_URL%"
echo Pushing to %REPO_URL% ...
git push -u origin main
if errorlevel 1 echo Push failed: make sure the repo exists, is EMPTY (no README), and you signed in.
pause
