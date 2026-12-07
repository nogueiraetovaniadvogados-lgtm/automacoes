@echo off
REM Duplo clique: cria ou troca a senha do Wagner ou do Thiago no sistema da VPS.
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0criar_acesso_vps.ps1"
echo.
pause
