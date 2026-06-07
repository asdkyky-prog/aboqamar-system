@echo off
chcp 65001 >nul
echo ========================================
echo   AboQamar Server - Production Mode
echo ========================================
echo.

echo Starting with Waitress (8 threads)...
echo Press Ctrl+C to stop
echo.

pip install waitress --quiet
python app.py

pause