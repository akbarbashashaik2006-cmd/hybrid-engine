@echo off
REM Quick Start Script for Hybrid AI Engine
REM Run this file to start the development server

echo.
echo ========================================
echo   Hybrid AI Engine - Quick Start
echo ========================================
echo.

REM Check if Python is installed
python --version >nul 2>&1
if %errorlevel% equ 0 (
    echo [✓] Python found! Starting server...
    echo.
    echo Server running at: http://localhost:8000
    echo.
    echo Press Ctrl+C to stop the server
    echo.
    python -m http.server 8000
    exit /b
)

REM If Python not found, try Node.js
node --version >nul 2>&1
if %errorlevel% equ 0 (
    echo [✓] Node.js found! Starting http-server...
    echo.
    echo Please wait (first run may be slow)...
    echo.
    npx http-server
    exit /b
)

REM If neither found, provide instructions
echo [!] Error: Neither Python nor Node.js found!
echo.
echo Please install one of:
echo  - Python: https://www.python.org/downloads/
echo  - Node.js: https://nodejs.org/
echo.
echo After installation, run this script again.
pause
