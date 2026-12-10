@echo off
REM Pagina do relatorio da manha (porta 8010) + tunel provisorio: religa o que tiver caido.
cd /d "%~dp0..\.."
powershell -NoProfile -ExecutionPolicy Bypass -File "%CD%\deploy\windows\relatorio_servidor.ps1" >> "%CD%\logs\relatorio-manha.log" 2>&1
