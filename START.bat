@echo off
setlocal EnableExtensions DisableDelayedExpansion
rem Run this file normally. Administrator rights are not required.
rem The server selects a free local port and opens the browser itself.
cd /d "%~dp0"
if errorlevel 1 goto folder_error

if not exist "server.py" goto missing_server
if not exist "requirements.txt" goto missing_requirements

if exist ".venv\Scripts\python.exe" goto check_venv
rem Keep executable names and arguments separate; do not store a command string.
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if not errorlevel 1 goto create_with_py
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if not errorlevel 1 goto create_with_python
goto missing_python

:create_with_py
echo Creating the local Python environment...
py -3 -m venv ".venv"
if errorlevel 1 goto venv_error
goto check_venv

:create_with_python
echo Creating the local Python environment...
python -m venv ".venv"
if errorlevel 1 goto venv_error

:check_venv
".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if errorlevel 1 goto invalid_venv
if not exist ".venv\requirements.installed.txt" goto install_requirements
fc /b "requirements.txt" ".venv\requirements.installed.txt" >nul 2>&1
if errorlevel 1 goto install_requirements
rem Verify the environment even when requirements have not changed.
".venv\Scripts\python.exe" -c "import aiohttp" >nul 2>&1
if errorlevel 1 goto install_requirements
goto run_server

:install_requirements
echo Installing dependencies. Internet access may be required...
rem Invalidate the old marker before attempting any environment changes.
if exist ".venv\requirements.installed.txt" del /q ".venv\requirements.installed.txt"
if exist ".venv\requirements.installed.txt" goto marker_error
".venv\Scripts\python.exe" -m pip --disable-pip-version-check install --quiet -r "requirements.txt"
if errorlevel 1 goto install_error
".venv\Scripts\python.exe" -c "import aiohttp" >nul 2>&1
if errorlevel 1 goto import_error
copy /y "requirements.txt" ".venv\requirements.installed.txt" >nul
if errorlevel 1 goto marker_error

:run_server
echo Starting Bybit Scanner. Keep this window open while using the scanner.
echo The server will choose a free local port and open your browser.
".venv\Scripts\python.exe" "server.py"
set "SCANNER_EXIT_CODE=%ERRORLEVEL%"
if not "%SCANNER_EXIT_CODE%"=="0" goto server_error
endlocal & exit /b 0

:folder_error
echo ERROR: Cannot open the scanner folder.
goto setup_error
:missing_server
echo ERROR: server.py is missing. Extract all scanner files into one folder.
goto setup_error
:missing_requirements
echo ERROR: requirements.txt is missing. Extract all scanner files into one folder.
goto setup_error
:missing_python
echo ERROR: Python 3.11 or newer was not found through py -3 or python.
echo Install Python for Windows with pip and venv, then run START.bat again.
goto setup_error
:venv_error
echo ERROR: Could not create the local .venv environment.
echo Check Python installation, free disk space, and folder write permissions.
goto setup_error
:invalid_venv
echo ERROR: The existing .venv does not contain a working Python 3.11 or newer.
echo Close the scanner, remove only its .venv folder, then run START.bat again.
goto setup_error
:install_error
echo ERROR: Dependency installation failed. Check the messages above.
echo Check your internet connection and run START.bat again.
goto setup_error
:import_error
echo ERROR: The aiohttp import check failed after dependency installation.
echo Check requirements.txt and your Python installation.
goto setup_error
:marker_error
echo ERROR: Cannot update the dependency marker inside .venv.
echo Check folder write permissions and run START.bat again.
goto setup_error
:server_error
echo.
echo ERROR: The server exited with code %SCANNER_EXIT_CODE%.
echo Review the error messages above before closing this window.
pause
endlocal & exit /b %SCANNER_EXIT_CODE%
:setup_error
echo.
pause
endlocal & exit /b 1
