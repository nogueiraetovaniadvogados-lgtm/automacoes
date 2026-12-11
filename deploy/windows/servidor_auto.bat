@echo off
REM ==========================================================================
REM  Sobe o sistema SEM janela, para o Agendador do Windows (ao entrar no Windows).
REM  Com ele rodando, a Controladoria puxa do SYNC a cada SYNC_CACHE_SEGUNDOS.
REM  Se a porta 8000 ja estiver em uso (sistema aberto), nao faz nada.
REM ==========================================================================
setlocal
chcp 65001 >nul
cd /d "%~dp0..\.."
set "RAIZ=%CD%"
if not exist "%RAIZ%\logs" mkdir "%RAIZ%\logs"

netstat -ano | findstr /R /C:":8000 .*LISTENING" >nul && exit /b 0

set "ESC_CONFIG_ENV=%RAIZ%\config\.env"
set "SISTEMA_DB=%RAIZ%\SISTEMA\backend\sistema_esc.db"
set "ESC_MEDIA_DIR=%RAIZ%\SISTEMA\backend\media"
set "SERVIR_FRONTEND=1"
set "DATABASE_URL=sqlite+aiosqlite:///%RAIZ:\=/%/SISTEMA/backend/sistema_esc.db"
set "PYTHONIOENCODING=utf-8"
REM Acesso pela rede privada do Tailscale (liberar_acesso_tailscale.bat cria o arquivo abaixo;
REM o Firewall so deixa entrar 100.64.0.0/10). Sem o arquivo: so este computador (127.0.0.1).
set "ESC_HOST=127.0.0.1"
if exist "%RAIZ%\config\acesso_tailscale.liberado" set "ESC_HOST=0.0.0.0"

cd /d "%RAIZ%\SISTEMA\backend"
"%RAIZ%\.venv\Scripts\python.exe" -m uvicorn app.main_vps:app --host %ESC_HOST% --port 8000 --workers 1 >> "%RAIZ%\logs\servidor.log" 2>&1
