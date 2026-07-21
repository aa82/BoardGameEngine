@echo off
setlocal
cd /d "%~dp0"

python --version >nul 2>&1
if errorlevel 1 (
  echo Python was not found. Install Python and enable "Add Python to PATH".
  pause
  exit /b 1
)

python -c "import flask, flask_sock" >nul 2>&1
if errorlevel 1 (
  echo Installing project requirements...
  python -m pip install -r requirements.txt
  if errorlevel 1 (
    echo Requirement installation failed.
    pause
    exit /b 1
  )
)

echo Starting Boardgame Engine graphical debugger...
python -m tools.gui_debugger

if errorlevel 1 pause
endlocal
