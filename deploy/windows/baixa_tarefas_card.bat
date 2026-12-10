@echo off
REM Baixa as tarefas de prazo quando o card da Controladoria e concluido. Agendador: a cada 10 minutos.
setlocal
chcp 65001 >nul
cd /d "%~dp0..\.."
set "RAIZ=%CD%"
if not exist "%RAIZ%\logs" mkdir "%RAIZ%\logs"
set "PYTHONIOENCODING=utf-8"
"%RAIZ%\.venv\Scripts\python.exe" "%RAIZ%\SYNC\baixa_tarefas_card.py" >> "%RAIZ%\logs\baixa-tarefas-card.log" 2>&1
