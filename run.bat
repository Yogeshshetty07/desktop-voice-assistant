@echo off
title ULTRA Voice Assistant Setup ^& Launch
color 05
echo =====================================================================
echo                __  __ _  _______ ____     _    
echo               ^|  ^|  ^| ^| ^|__   __^|  _ \   / \   
echo               ^| ^|  ^| ^| ^|    ^| ^|  ^| ^|_) ^| / _ \  
echo               ^| ^|__^| ^| ^|___ ^| ^|  ^|  _ ^/ / ___ \ 
echo                \_____^/______^|_^|  ^|_^| \_\/_/   \_\
echo.
echo           Secure Desktop Voice Assistant Core v1.0
echo =====================================================================
echo.

cd /d "%~dp0"

:: Check if Python is installed
python --version >nul 2>&1
if %errorlevel% neq 0 (
    color 0c
    echo [ERROR] Python is not installed or not added to your system PATH.
    echo Please install Python 3.8+ and check "Add Python to PATH" during setup.
    pause
    exit /b
)

:: Check if virtual environment exists, if not, create it
if not exist ".venv" (
    echo [INFO] Creating Python virtual environment...
    python -m venv .venv
    if %errorlevel% neq 0 (
        color 0c
        echo [ERROR] Failed to create virtual environment.
        pause
        exit /b
    )
    echo [INFO] Virtual environment created successfully.
)

:: Install/Upgrade dependencies using local venv Python
echo [INFO] Restoring Python dependencies...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if %errorlevel% neq 0 (
    color 0c
    echo [ERROR] Failed to install dependencies. Check your internet connection.
    pause
    exit /b
)

:: Pre-launch browser
echo [INFO] Opening UI dashboard...
start "" "http://localhost:8000"

:: Start server using virtual environment python directly from root
echo [INFO] Starting FastAPI server on http://localhost:8000...
echo [INFO] Press Ctrl+C in this terminal to stop the assistant.
".venv\Scripts\python.exe" -m backend.main
pause
