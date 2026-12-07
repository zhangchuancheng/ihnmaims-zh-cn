@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Classic\Install-Classic.ps1" -Action Play %*
if errorlevel 1 pause
