@echo off
setlocal
cd /d "%~dp0"
set "PYTHON_BIN=python"
if exist ".venv\Scripts\python.exe" set "PYTHON_BIN=.venv\Scripts\python.exe"
"%PYTHON_BIN%" -m PyInstaller --noconfirm --clean tournoi.spec
if errorlevel 1 exit /b %errorlevel%
echo Bundle cree : dist\TournoiJeuxInsolites\TournoiJeuxInsolites.exe
