@echo off
setlocal
echo Starting KTTC FAQ Chatbot backend and frontend...
if not exist "%~dp0backend\app.py" (
  echo ERROR: backend\app.py not found.
  pause
  exit /b 1
)
if not exist "%~dp0frontend\package.json" (
  echo ERROR: frontend\package.json not found.
  pause
  exit /b 1
)
start "KTTC Backend" cmd /k "cd /d "%~dp0backend" && python app.py"
start "KTTC Frontend" cmd /k "cd /d "%~dp0frontend" && if not exist node_modules (npm install) && npm start"
start "" "http://localhost:3000"
echo Frontend should open in your browser. If it does not, navigate to http://localhost:3000 manually.
pause
