@echo off
REM AMANHA 2/2: autoriza o OneDrive do escritorio na VPS e monta como Y: (/mnt/y).
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0vps_ligar_onedrive.ps1"
echo.
pause
