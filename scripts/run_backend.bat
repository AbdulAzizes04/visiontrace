@echo off
setlocal EnableExtensions
title VisionTrace AI - Backend (8000)

set "ROOT_DIR=%~dp0.."
for %%I in ("%ROOT_DIR%") do set "ROOT_DIR=%%~fI"
set "BACKEND_DIR=%ROOT_DIR%\backend"
set "PYTHONPATH=%BACKEND_DIR%"
set "YOLO_CONFIG_DIR=%ROOT_DIR%\.ultralytics"

set "PY_EXE="
where py >nul 2>&1
if not errorlevel 1 (
    for /f "delims=" %%P in ('py -3.11 -c "import sys; print(sys.executable)" 2^>nul') do set "PY_EXE=%%P"
)
if not defined PY_EXE (
    if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" (
        set "PY_EXE=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
    )
)
if not defined PY_EXE (
    for /f "delims=" %%P in ('where python 2^>nul') do (
        if not defined PY_EXE set "PY_EXE=%%P"
    )
)

if not defined PY_EXE (
    echo [ERROR] Python not found. Run setup.bat first.
    pause
    exit /b 1
)

if not exist "%YOLO_CONFIG_DIR%" mkdir "%YOLO_CONFIG_DIR%"
echo Starting VisionTrace AI FastAPI Backend Server on http://127.0.0.1:8000 ...
echo Using Python: %PY_EXE%
cd /d "%BACKEND_DIR%"
"%PY_EXE%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
pause
endlocal
