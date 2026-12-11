@echo off
setlocal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0run-bacnet.ps1" -Gui
exit /b %ERRORLEVEL%
