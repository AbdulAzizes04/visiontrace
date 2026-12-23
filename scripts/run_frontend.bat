@echo off
setlocal EnableExtensions
title VisionTrace AI - Frontend (5173)

echo Starting VisionTrace AI React Frontend Dev Server on http://localhost:5173/ ...
cd /d "%~dp0..\frontend"
call npm run dev
pause
endlocal
