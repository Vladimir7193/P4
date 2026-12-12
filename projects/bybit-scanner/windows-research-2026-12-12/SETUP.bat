@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
where py >nul 2>&1
if errorlevel 1 goto use_python
py -3 -c "import sys; assert (3,11) <= sys.version_info[:2] < (3,16), 'Use Python 3.11-3.15 x64'"
if errorlevel 1 goto fail
py -3 -m venv .venv
goto install
:use_python
python -c "import sys; assert (3,11) <= sys.version_info[:2] < (3,16), 'Use Python 3.11-3.15 x64'"
if errorlevel 1 goto fail
python -m venv .venv
:install
if not exist ".venv\Scripts\python.exe" goto fail
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m unittest discover -s tests -v
if errorlevel 1 goto fail
echo Setup and offline tests OK. Run RUN-RESEARCH.bat
pause
exit /b 0
:fail
echo Setup failed. Install Python x64 3.11-3.15 from python.org and retry.
pause
exit /b 1
