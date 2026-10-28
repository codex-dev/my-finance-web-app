@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Creating Python virtual environment...
  py -3 -m venv .venv
  if errorlevel 1 (echo Python 3.11+ is required. Install it from https://www.python.org/downloads/windows/ & pause & exit /b 1)
  .venv\Scripts\python.exe -m pip install --upgrade pip
  .venv\Scripts\python.exe -m pip install -r backend\requirements.txt
)
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
if errorlevel 1 (echo Could not install backend dependencies. Check your internet connection. & pause & exit /b 1)
if not exist "frontend\node_modules" (
  echo Installing frontend packages...
  where npm >nul 2>nul
  if errorlevel 1 (echo Node.js LTS is required. Install it from https://nodejs.org/ & pause & exit /b 1)
  cd frontend
  call npm install
  if errorlevel 1 (pause & exit /b 1)
  cd ..
)
start "My Finance API" /min cmd /k "cd /d ""%~dp0backend"" && ""%~dp0.venv\Scripts\python.exe"" -m uvicorn app:app --host 127.0.0.1 --port 8000"
start "My Finance UI" /min cmd /k "cd /d ""%~dp0frontend"" && npm run dev"
echo Waiting for My Finance API...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ok=$false; for($i=0;$i -lt 60;$i++){try{$r=Invoke-WebRequest -UseBasicParsing 'http://127.0.0.1:8000/api/health' -TimeoutSec 1;if($r.StatusCode -eq 200){$ok=$true;break}}catch{};Start-Sleep -Milliseconds 500};if(-not $ok){exit 1}"
if errorlevel 1 (echo The API did not become ready. Check the My Finance API window. & pause & exit /b 1)
echo Waiting for My Finance interface...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ok=$false; for($i=0;$i -lt 60;$i++){try{$r=Invoke-WebRequest -UseBasicParsing 'http://127.0.0.1:5173' -TimeoutSec 1;if($r.StatusCode -eq 200){$ok=$true;break}}catch{};Start-Sleep -Milliseconds 500};if(-not $ok){exit 1}"
if errorlevel 1 (echo The interface did not become ready. Check the My Finance UI window. & pause & exit /b 1)
start "" http://127.0.0.1:5173
endlocal
