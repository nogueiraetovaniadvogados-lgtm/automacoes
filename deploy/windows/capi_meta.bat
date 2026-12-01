@echo off
REM ==========================================================================
REM  CAPI do Meta a partir do Funil de vendas do Infinitum - Agendador do Windows, de hora em hora.
REM ==========================================================================
setlocal
chcp 65001 >nul
cd /d "%~dp0..\.."
set "RAIZ=%CD%"
if not exist "%RAIZ%\logs" mkdir "%RAIZ%\logs"
set "ESC_CONFIG_ENV=%RAIZ%\config\.env"
set "PYTHONIOENCODING=utf-8"
echo [%date% %time%] >> "%RAIZ%\logs\capi-meta.log"
"%RAIZ%\.venv\Scripts\python.exe" "%RAIZ%\SYNC\capi_infinitum.py" --enviar >> "%RAIZ%\logs\capi-meta.log" 2>&1
