@echo off
rem Instala a rotina do SDR para o usuario logado, de segunda a sexta:
rem   09h10 abre o Claude com /sdr-manha   |   17h30 abre o Claude com /sdr-fechamento
rem Rodar UMA vez, no computador do SDR, com duplo clique.
set "AQUI=%~dp0"
set "PYW=%AQUI%..\..\..\.venv\Scripts\pythonw.exe"
if not exist "%PYW%" (
  echo Nao achei o Python do kit em "%PYW%". Rode antes o instalar.bat do kit.
  pause
  exit /b 1
)
schtasks /Delete /F /TN "N&T - Manha do SDR" >nul 2>&1
schtasks /Create /F /SC WEEKLY /D MON,TUE,WED,THU,FRI /ST 09:10 /TN "N&T - SDR 1 Manha" /TR "\"%PYW%\" \"%AQUI%abrir_claude.py\" /sdr-manha"
schtasks /Create /F /SC WEEKLY /D MON,TUE,WED,THU,FRI /ST 17:30 /TN "N&T - SDR 2 Fechamento" /TR "\"%PYW%\" \"%AQUI%abrir_claude.py\" /sdr-fechamento"
echo.
echo Pronto: 9h10 conversa da manha e 17h30 fechamento do dia, de segunda a sexta.
pause
