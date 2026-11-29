@echo off
setlocal EnableExtensions DisableDelayedExpansion
rem OPTIONAL: Run this file yourself only if you want startup at Windows sign-in.
rem Creates a shortcut for the current user only. No administrator rights needed.
rem The shortcut opens a normal console and runs START.bat, which opens a browser.
rem Keep this folder in the same location, or run this file again after moving it.
set "BYBIT_SCANNER_DIR=%~dp0"
if not exist "%~dp0START.bat" goto missing_launcher
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -NonInteractive -Command "$ErrorActionPreference = 'Stop'; try { $folder = $env:BYBIT_SCANNER_DIR; $start = Join-Path $folder 'START.bat'; $startup = [Environment]::GetFolderPath('Startup'); if ([string]::IsNullOrWhiteSpace($startup)) { throw 'The current-user Startup folder is unavailable.' }; $link = Join-Path $startup 'Bybit Local Scanner.lnk'; $shell = New-Object -ComObject WScript.Shell; $shortcut = $shell.CreateShortcut($link); $shortcut.TargetPath = $env:ComSpec; $shortcut.Arguments = '/d /c call ' + [char]34 + $start + [char]34; $shortcut.WorkingDirectory = $folder; $shortcut.WindowStyle = 1; $shortcut.Description = 'Start the local Bybit scanner at sign-in'; $shortcut.Save(); Write-Host 'Autostart enabled for the current Windows user.' } catch { [Console]::Error.WriteLine('ERROR: ' + $_.Exception.Message); exit 1 }"
if errorlevel 1 goto shortcut_error
echo Run AUTOSTART-OFF.bat to disable it. The scanner was not started now.
pause
endlocal & exit /b 0

:missing_launcher
echo ERROR: START.bat is missing. Keep all scanner files in the same folder.
goto failed
:shortcut_error
echo ERROR: Could not create the current-user Startup shortcut.
echo Review the message above. No administrator rights or policy changes are needed.
:failed
pause
endlocal & exit /b 1
