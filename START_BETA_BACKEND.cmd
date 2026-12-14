@echo off
cd /d "%~dp0"
".venv312\Scripts\python.exe" run_beta_backend.py
if errorlevel 1 pause
