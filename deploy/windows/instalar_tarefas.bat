@echo off
REM ==========================================================================
REM  Instalador do sistema no Windows: duplo clique.
REM  Cria o .venv, instala os pacotes e cria as tarefas do Agendador.
REM  Sem argumento pergunta o modo; ou: instalar_tarefas.bat completo | servidor | remover
REM ==========================================================================
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar_tarefas.ps1" %1
echo.
pause
