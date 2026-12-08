@echo off
REM AMANHA 1/2: login do Claude (assinatura) na VPS e liga a ponte do Claude.
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0vps_login_claude.ps1"
echo.
pause
