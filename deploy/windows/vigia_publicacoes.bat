@echo off
REM ==========================================================================
REM  Vigia de publicacoes - chamado pelo Agendador do Windows (camadas 1 e 2).
REM ==========================================================================
setlocal
chcp 65001 >nul
cd /d "%~dp0..\.."
set "RAIZ=%CD%"
if not exist "%RAIZ%\logs" mkdir "%RAIZ%\logs"
set "ESC_CONFIG_ENV=%RAIZ%\config\.env"
set "PYTHONIOENCODING=utf-8"
"%RAIZ%\.venv\Scripts\python.exe" "%RAIZ%\SYNC\vigia_publicacoes.py" --aplicar >> "%RAIZ%\logs\vigia-publicacoes.log" 2>&1
