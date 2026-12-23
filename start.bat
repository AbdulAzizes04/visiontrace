@echo off
setlocal EnableExtensions
title VisionTrace AI - Launcher

set "ROOT_DIR=%~dp0"
if "%ROOT_DIR:~-1%"=="\" set "ROOT_DIR=%ROOT_DIR:~0,-1%"
set "FRONTEND_DIR=%ROOT_DIR%\frontend"
set "BACKEND_URL=http://127.0.0.1:8000"
set "HEALTH_URL=http://127.0.0.1:8000/api/v1/system/health"
set "DOCS_URL=http://127.0.0.1:8000/docs"
set "FRONTEND_URL=http://localhost:5173/"

echo ============================================================================
echo   VisionTrace AI - Starting Backend and Frontend Servers
echo ============================================================================
echo.

if not exist "%FRONTEND_DIR%\node_modules" (
    echo [ERROR] Frontend node_modules not found.
    echo Please run setup.bat first to install all dependencies.
    pause
    exit /b 1
)

:: 1. Launch Backend server in its own titled window
echo [1/3] Starting Backend FastAPI server on %BACKEND_URL% ...
start "VisionTrace AI - Backend (8000)" "%ROOT_DIR%\scripts\run_backend.bat"

:: 2. Launch Frontend dev server in its own titled window
echo [2/3] Starting Frontend React/Vite server on %FRONTEND_URL% ...
start "VisionTrace AI - Frontend (5173)" "%ROOT_DIR%\scripts\run_frontend.bat"

:: 3. Wait briefly for both servers to come online (up to ~25 seconds)
echo [3/3] Waiting for servers to become ready...
powershell -NoProfile -Command "$deadline=(Get-Date).AddSeconds(25); $bOk=$false; $fOk=$false; while((Get-Date) -lt $deadline -and (-not ($bOk -and $fOk))){ if(-not $bOk){ try{ $r=Invoke-WebRequest -Uri '%HEALTH_URL%' -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop; if($r.StatusCode -eq 200){$bOk=$true} }catch{} }; if(-not $fOk){ try{ $r=Invoke-WebRequest -Uri '%FRONTEND_URL%' -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop; if($r.StatusCode -eq 200){$fOk=$true} }catch{} }; if(-not ($bOk -and $fOk)){ Start-Sleep -Milliseconds 700 } }; Write-Host ('  Backend ready:  ' + $bOk); Write-Host ('  Frontend ready: ' + $fOk)"

:: 4. Open Frontend and API Docs in default browser
echo.
echo Opening browser tabs...
start "" "%FRONTEND_URL%"
start "" "%DOCS_URL%"

echo.
echo ============================================================================
echo   VisionTrace AI is running!
echo   - Web App UI:    %FRONTEND_URL%
echo   - FastAPI Docs:  %DOCS_URL%
echo   - Health Check:  %HEALTH_URL%
echo.
echo   Demo Login Credentials:
echo   - Investigator:  investigator / investigator123
echo   - Admin:         admin / admin123
echo.
echo   To stop the app, close the two server terminal windows.
echo ============================================================================
echo.
pause
endlocal
