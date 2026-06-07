@echo off
chcp 65001 >nul
echo ========================================
echo   AboQamar Client - Build Script
echo ========================================
echo.

if not exist "client_app.py" (
    echo [ERROR] client_app.py not found!
    pause
    exit /b 1
)

echo [1/3] Cleaning...
if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"

echo [2/3] Building...
pyinstaller --noconsole --onefile --clean ^
    --name "AboQamar_Client" ^
    --icon "111.ico" ^
    --hidden-import=pyttsx3 ^
    --hidden-import=pyttsx3.drivers ^
    --hidden-import=pyttsx3.drivers.sapi5 ^
    --hidden-import=requests ^
    --hidden-import=concurrent.futures ^
    client_app.py

echo [3/3] Done!
if exist "dist\AboQamar_Client.exe" (
    echo.
    echo ✅ BUILD SUCCESSFUL!
    echo File: dist\AboQamar_Client.exe
    explorer dist
) else (
    echo ❌ BUILD FAILED!
)

pause