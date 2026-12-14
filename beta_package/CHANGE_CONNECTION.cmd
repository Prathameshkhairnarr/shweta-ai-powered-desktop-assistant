@echo off
if not exist "%LOCALAPPDATA%\Programs\ShwetaBeta\ShwetaBeta.exe" (
  echo Install Shweta Beta first.
  pause
  exit /b 1
)
echo Close any running Shweta Beta instance before changing the connection.
start "" "%LOCALAPPDATA%\Programs\ShwetaBeta\ShwetaBeta.exe" --setup
