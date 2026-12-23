@echo off
setlocal EnableExtensions EnableDelayedExpansion
title VisionTrace AI - Setup

set "ROOT_DIR=%~dp0"
if "%ROOT_DIR:~-1%"=="\" set "ROOT_DIR=%ROOT_DIR:~0,-1%"
set "BACKEND_DIR=%ROOT_DIR%\backend"
set "FRONTEND_DIR=%ROOT_DIR%\frontend"
set "YOLO_CONFIG_DIR=%ROOT_DIR%\.ultralytics"

echo ============================================================================
echo   VisionTrace AI - One-Click Environment Setup
echo   Project Root: %ROOT_DIR%
echo ============================================================================
echo.

:: 1. Locate Python 3.11 executable path (preferred for ML/PyTorch stack)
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
    echo [ERROR] Python was not found on this system.
    echo Please install Python 3.11 from https://www.python.org/downloads/
    pause
    exit /b 1
)

echo [1/5] Using Python: %PY_EXE%
"%PY_EXE%" --version
echo.

:: 2. Verify Node.js and npm
where node >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Node.js was not found on this system.
    echo Please install Node.js 18+ from https://nodejs.org/
    pause
    exit /b 1
)
where npm >nul 2>&1
if errorlevel 1 (
    echo [ERROR] npm was not found on this system.
    pause
    exit /b 1
)
echo [2/5] Node.js and npm detected:
node --version
call npm --version
echo.

:: 3. Prepare .env and required directories
echo [3/5] Preparing configuration and storage directories...
if not exist "%ROOT_DIR%\.env" (
    if exist "%ROOT_DIR%\.env.example" (
        copy /Y "%ROOT_DIR%\.env.example" "%ROOT_DIR%\.env" >nul
        echo   Created .env from .env.example
    ) else (
        echo   [WARN] .env.example not found, skipping .env creation.
    )
) else (
    echo   .env already exists.
)

for %%D in (
    "%ROOT_DIR%\storage\videos"
    "%ROOT_DIR%\storage\videos\anonymized"
    "%ROOT_DIR%\storage\frames"
    "%ROOT_DIR%\storage\crops"
    "%ROOT_DIR%\storage\searches"
    "%ROOT_DIR%\storage\reports\analytics"
    "%ROOT_DIR%\outputs\investigations"
    "%ROOT_DIR%\outputs\reports"
    "%ROOT_DIR%\.ultralytics"
) do (
    if not exist "%%~D" mkdir "%%~D"
)
echo   Directories ready.
echo.

:: 4. Install Backend Python dependencies
echo [4/5] Installing backend Python dependencies...
"%PY_EXE%" -m pip install --upgrade pip --quiet
"%PY_EXE%" -m pip install -r "%BACKEND_DIR%\requirements.txt"
if errorlevel 1 (
    echo [ERROR] Failed to install backend Python dependencies.
    pause
    exit /b 1
)
echo   Backend dependencies installed.
echo.

:: 5. Install Frontend Node dependencies
echo [5/5] Installing frontend dependencies (npm install)...
pushd "%FRONTEND_DIR%"
call npm install
if errorlevel 1 (
    popd
    echo [ERROR] Failed to install frontend npm dependencies.
    pause
    exit /b 1
)
popd
echo   Frontend dependencies installed.
echo.

:: 6. Initialize DB tables, run safe additive migrations, and seed default accounts
echo [DB] Initializing database schema and safe migrations...
pushd "%BACKEND_DIR%"
set "PYTHONPATH=%BACKEND_DIR%"
"%PY_EXE%" -c "from app.main import startup_db_and_seed; startup_db_and_seed(); print('  Database schema, migrations, and default users verified.')"
if errorlevel 1 (
    echo [WARN] Database initialization reported an issue. Check logs above.
)
popd
echo.

echo ============================================================================
echo   SETUP COMPLETE!
echo   Double-click start.bat to launch both Backend and Frontend servers.
echo ============================================================================
echo.
pause
endlocal
