@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (echo Python 3.11 or newer is required. & pause & exit /b 1)
where npm >nul 2>nul
if errorlevel 1 (echo Node.js LTS with npm is required to build the UI. & pause & exit /b 1)
if not exist "assets\my-finance.ico" (echo Missing assets\my-finance.ico. & pause & exit /b 1)
echo [1/4] Installing Python build dependencies...
py -3 -m pip install --upgrade pip
py -3 -m pip install -r requirements-desktop.txt
if errorlevel 1 (echo Python dependency installation failed. & pause & exit /b 1)
echo [2/4] Installing frontend dependencies...
cd frontend
call npm install
if errorlevel 1 (cd .. & echo npm install failed. & pause & exit /b 1)
echo [3/4] Building React frontend...
if exist tsconfig.tsbuildinfo del tsconfig.tsbuildinfo
call npm run build
if errorlevel 1 (cd .. & echo Frontend build failed. & pause & exit /b 1)
cd ..
echo [4/4] Packaging My Finance into one Windows executable...
echo Cleaning previous build files...
taskkill /F /IM "My Finance.exe" >nul 2>&1
timeout /t 2 /nobreak >nul
if exist "build" rmdir /S /Q "build"
if exist "dist" rmdir /S /Q "dist"
if exist "build" (
    echo ERROR: Could not remove the build folder. Close any process using it and retry.
    pause
    exit /b 1
)
if exist "dist" (
    echo ERROR: Could not remove the dist folder. Close My Finance.exe and retry.
    pause
    exit /b 1
)
py -3 -m PyInstaller --noconfirm --clean --onefile --windowed --name "My Finance" --icon "assets\my-finance.ico" --add-data "frontend\dist;frontend\dist" --add-data "assets\my-finance.ico;assets" --collect-all webview --collect-all uvicorn --collect-all sqlalchemy --collect-all cryptography --hidden-import backend.app --hidden-import webview.platforms.edgechromium --hidden-import webview.platforms.winforms desktop.py
if errorlevel 1 (echo Packaging failed. & pause & exit /b 1)
echo.
echo Build complete: dist\My Finance.exe
echo Copy only this EXE to another folder to run the app. Financial data remains in %%USERPROFILE%%\.local-finance-app\
pause
