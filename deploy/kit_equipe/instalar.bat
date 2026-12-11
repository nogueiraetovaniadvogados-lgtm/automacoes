@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo ==== Kit da equipe - Nogueira ^& Tovani ====
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo [ERRO] Python nao encontrado. Instale pelo python.org marcando "Add python.exe to PATH" e rode de novo.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Criando o ambiente Python...
  python -m venv .venv
  if errorlevel 1 ( echo [ERRO] Nao consegui criar o .venv. & pause & exit /b 1 )
)

echo Instalando as bibliotecas...
".venv\Scripts\python.exe" -m pip install --upgrade pip -q
".venv\Scripts\python.exe" -m pip install -r requirements.txt -q
if errorlevel 1 ( echo [ERRO] Falha no pip install. & pause & exit /b 1 )

if not exist "config\.env" (
  copy "config\.env.example" "config\.env" >nul
  echo Criado config\.env (vazio; chaves so com o Dr. Wagner^).
)

if not exist "SISTEMA\backend\app\juridico\modelos\TIMBRADO.docx" (
  echo.
  echo [ATENCAO] Falta o TIMBRADO.docx. Copie da maquina do Dr. Thiago para:
  echo           %~dp0SISTEMA\backend\app\juridico\modelos\TIMBRADO.docx
)

echo.
echo Pronto. Abra esta pasta no VS Code e use o Claude Code.
pause
