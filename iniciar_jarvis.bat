@echo off
setlocal
TITLE J.A.R.V.I.S. Mark V - System Initialization
color 0a
cls
pushd "%~dp0"

echo ========================================================
echo        INICIALIZANDO SISTEMA J.A.R.V.I.S. MARK V
echo ========================================================

if not exist .env (
    echo [ERRO] Arquivo .env nao encontrado. Configure GEMINI_API_KEY, VAULT_KEY e JARVIS_TOKEN.
    popd
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Criando ambiente virtual Python...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERRO] Nao foi possivel criar o ambiente virtual.
        popd
        pause
        exit /b 1
    )
)

echo [2/3] Verificando dependencias do Cérebro Central...
".venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet
if errorlevel 1 (
    echo [ERRO] Falha ao instalar dependencias do Cérebro Central.
    popd
    pause
    exit /b 1
)

echo [3/3] Iniciando o Nucleo Cérebro na porta 8000...
".venv\Scripts\python.exe" cerebro_api.py
set EXIT_CODE=%ERRORLEVEL%

popd
pause
exit /b %EXIT_CODE%
