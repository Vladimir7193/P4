@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist ".venv\Scripts\python.exe" goto missing
".venv\Scripts\python.exe" run_live.py %*
set CODE=%ERRORLEVEL%
echo Research process exited. Export only after the process has stopped.
pause
exit /b %CODE%
:missing
echo Run SETUP.bat first.
pause
exit /b 1
