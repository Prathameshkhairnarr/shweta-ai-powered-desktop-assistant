@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0rollback-public-beta.ps1"
if errorlevel 1 pause
