@echo off
REM PASSO 1 (computador do Thiago): desliga Vigia e CAPI aqui e deixa banco + estado no X: para a VPS.
REM   robos_exportar_para_vps.bat voltar  -> religa as rotinas aqui
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0robos_exportar_para_vps.ps1" %1
echo.
pause
