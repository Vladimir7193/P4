@echo off
setlocal EnableExtensions DisableDelayedExpansion
rem OPTIONAL: Run this file yourself to remove the shortcut created by AUTOSTART-ON.
rem This does not stop a running scanner or remove Python, .venv, or scanner files.
rem Only the named shortcut in the current user's Startup folder is removed.
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -NonInteractive -Command "$ErrorActionPreference = 'Stop'; try { $startup = [Environment]::GetFolderPath('Startup'); if ([string]::IsNullOrWhiteSpace($startup)) { throw 'The current-user Startup folder is unavailable.' }; $link = Join-Path $startup 'Bybit Local Scanner.lnk'; if (Test-Path -LiteralPath $link) { Remove-Item -LiteralPath $link -Force; Write-Host 'Autostart disabled for the current Windows user.' } else { Write-Host 'Autostart is already disabled: the shortcut does not exist.' } } catch { [Console]::Error.WriteLine('ERROR: ' + $_.Exception.Message); exit 1 }"
if errorlevel 1 goto shortcut_error
pause
endlocal & exit /b 0

:shortcut_error
echo ERROR: Could not remove the current-user Startup shortcut.
echo Review the message above. No administrator rights or policy changes are needed.
pause
endlocal & exit /b 1
