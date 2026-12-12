@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
echo Stop the research logger with Ctrl+C BEFORE exporting.
pause
if not exist ".venv\Scripts\python.exe" exit /b 1
".venv\Scripts\python.exe" export_results.py
pause
