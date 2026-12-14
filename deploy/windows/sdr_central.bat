@echo off
REM ==========================================================================
REM  Rotina do SDR no sistema central - Agendador do Windows, a cada 15 minutos.
REM  ZapSign -> X:\Comercial NTM\SDR\contratos_zapsign.json (de hora em hora)
REM  Relatorio das 17h30 da SDR -> Gmail do escritorio
REM  So UMA maquina pode rodar isto (senao o relatorio sai em dobro).
REM ==========================================================================
setlocal
chcp 65001 >nul
cd /d "%~dp0..\.."
set "RAIZ=%CD%"
if not exist "%RAIZ%\logs" mkdir "%RAIZ%\logs"
set "PYTHONIOENCODING=utf-8"
"%RAIZ%\.venv\Scripts\python.exe" "%RAIZ%\INTEGRACOES\sdr_central.py" >> "%RAIZ%\logs\sdr-central.log" 2>&1
