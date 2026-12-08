@echo off
REM PASSO 2 (computador do Wagner): leva banco + estado do CAPI do X: para as VPS e liga Vigia e CAPI la.
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0robos_importar_na_vps.ps1" %*
echo.
pause
