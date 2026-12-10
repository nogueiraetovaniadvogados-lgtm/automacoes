@echo off
REM Copie o token da Meta (Ctrl+C) e de dois cliques aqui: grava WHATSAPP_CLOUD_TOKEN no config\.env.
powershell -NoProfile -ExecutionPolicy Bypass -STA -File "%~dp0colar_token_whatsapp.ps1"
