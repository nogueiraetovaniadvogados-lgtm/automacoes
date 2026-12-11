@echo off
REM ==========================================================================
REM  Deixa o painel DESTE computador (localhost:8000) ser aberto pelos outros
REM  computadores do escritorio pela rede privada do Tailscale (11/12/2026).
REM  Uso: no computador que roda as rotinas (hoje o do Thiago), clique com o
REM  botao direito > Executar como administrador. Roda uma vez.
REM    liberar_acesso_tailscale.bat            libera
REM    liberar_acesso_tailscale.bat desfazer   volta a ser so este computador
REM  Seguranca: o Firewall so deixa entrar na porta 8000 quem vem do Tailscale
REM  (100.64.0.0/10); a rede do escritorio, o Wi-Fi e a internet ficam de fora.
REM ==========================================================================
setlocal
chcp 65001 >nul
cd /d "%~dp0..\.."
set "RAIZ=%CD%"

net session >nul 2>&1
if errorlevel 1 (
  echo Precisa rodar como administrador: botao direito no arquivo ^> Executar como administrador.
  pause
  exit /b 1
)

netsh advfirewall firewall delete rule name="NT Painel 8000 - Tailscale" >nul 2>&1
netsh advfirewall firewall delete rule name="NT Painel 8000 - bloqueia o resto" >nul 2>&1

if /i "%~1"=="desfazer" (
  del /q "%RAIZ%\config\acesso_tailscale.liberado" >nul 2>&1
  echo Acesso pela rede desligado. O painel volta a abrir so neste computador.
) else (
  netsh advfirewall firewall add rule name="NT Painel 8000 - Tailscale" dir=in action=allow protocol=TCP localport=8000 remoteip=100.64.0.0/10 >nul
  netsh advfirewall firewall add rule name="NT Painel 8000 - bloqueia o resto" dir=in action=block protocol=TCP localport=8000 remoteip=0.0.0.0-100.63.255.255,100.128.0.0-255.255.255.255 >nul
  echo liberado em %DATE% %TIME%> "%RAIZ%\config\acesso_tailscale.liberado"
  echo Acesso pelo Tailscale ligado.
)

REM reinicia o servidor para valer o novo endereco
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /R /C:"[:.]8000 .*LISTENING"') do taskkill /PID %%p /F >nul 2>&1
timeout /t 2 >nul
schtasks /Run /TN "Servidor do sistema" >nul 2>&1 || start "" /min "%RAIZ%\deploy\windows\servidor_auto.bat"
timeout /t 8 >nul

echo.
echo Endereco para os outros computadores (com o Tailscale aberto e na mesma conta):
where tailscale >nul 2>&1 && (
  for /f %%i in ('tailscale ip -4') do echo   http://%%i:8000
  echo   ou http://%COMPUTERNAME%:8000
) || echo   O Tailscale nao esta instalado neste computador: instale em tailscale.com/download e rode este arquivo de novo.
echo.
pause
