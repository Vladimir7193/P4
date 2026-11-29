@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto missing
echo Offline scanner diagnostics. Bybit and Telegram will NOT be contacted.
".venv\Scripts\python.exe" "self_check.py"
set "RESULT=%ERRORLEVEL%"
echo.
pause
endlocal & exit /b %RESULT%
:missing
echo Run START.bat once to prepare the local Python environment, then run CHECK.bat.
pause
endlocal & exit /b 1
