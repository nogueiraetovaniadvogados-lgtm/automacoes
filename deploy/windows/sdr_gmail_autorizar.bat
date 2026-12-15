@echo off
REM Autoriza (uma vez) o envio do relatorio do SDR pelo Gmail do escritorio. Duplo clique.
cd /d "%~dp0..\.."
chcp 65001 >nul
".venv\Scripts\python.exe" "INTEGRACOES\sdr_gmail_autorizar.py"
pause
