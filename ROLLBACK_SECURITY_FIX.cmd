@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0rollback-security-fix.ps1"
if errorlevel 1 pause
