@echo off
REM ==========================================================================
REM  Relatorio da manha da controladoria - Agendador do Windows, 8h dos dias uteis.
REM  Garante pagina + tunel de pe, gera o relatorio e manda o link pelo WhatsApp oficial.
REM  Log: logs\relatorio-manha.log
REM ==========================================================================
setlocal
chcp 65001 >nul
cd /d "%~dp0..\.."
set "RAIZ=%CD%"
if not exist "%RAIZ%\logs" mkdir "%RAIZ%\logs"
set "PYTHONIOENCODING=utf-8"
powershell -NoProfile -ExecutionPolicy Bypass -File "%RAIZ%\deploy\windows\relatorio_servidor.ps1" >> "%RAIZ%\logs\relatorio-manha.log" 2>&1
"%RAIZ%\.venv\Scripts\python.exe" "%RAIZ%\SYNC\relatorio_manha.py" >> "%RAIZ%\logs\relatorio-manha.log" 2>&1
"%RAIZ%\.venv\Scripts\python.exe" "%RAIZ%\SYNC\relatorio_aplicar.py" >> "%RAIZ%\logs\relatorio-aplicar.log" 2>&1
