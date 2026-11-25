@echo off
rem Диагностика «Практикума KiCad 10». Двойной щелчок.
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0diagnose.ps1" %*
echo.
pause
