@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"
if not defined DMF_DATA_DIR set "DMF_DATA_DIR=%LOCALAPPDATA%\DMF_Contabil_Hub_TESTE_GITHUB_20261020"
echo [BASE LOCAL] %DMF_DATA_DIR%
title DMF Contabil Hub v1.0.6 - Fluxo linear
echo ==========================================================
echo       DMF CONTABIL HUB - Inicializador Windows GitHub testado
echo ==========================================================
echo Pasta: %CD%
echo.
if not exist "requirements.txt" (
    echo [ERRO] Pacote incompleto: requirements.txt ausente.
    echo Extraia TODO o ZIP em uma pasta nova antes de iniciar.
    pause
    exit /b 1
)
if not exist "verificar_dependencias.py" (
    echo [ERRO] Pacote incompleto: verificar_dependencias.py ausente.
    pause
    exit /b 1
)
if exist ".venv\Scripts\python.exe" goto :env_ready
if exist ".venv" (
    echo [ERRO] Ja existe uma pasta .venv incompleta nesta instalacao.
    echo Renomeie a pasta .venv para .venv_antiga e tente novamente.
    echo Nao exclua outros arquivos do projeto.
    pause
    exit /b 1
)
echo [1/4] Criando ambiente virtual. Detectando Python instalado...
where py >nul 2>nul
if not errorlevel 1 (
    echo [INFO] Versoes registradas no gerenciador Python:
    py -0p
    echo.
    call :try_venv py -3.12
    if not errorlevel 1 goto :env_ready
    call :try_venv py -3.11
    if not errorlevel 1 goto :env_ready
    call :try_venv py -3
    if not errorlevel 1 goto :env_ready
)
where python >nul 2>nul
if not errorlevel 1 (
    call :try_venv python
    if not errorlevel 1 goto :env_ready
)
echo.
echo [ERRO] Nao foi possivel criar .venv com Python 3.11 a 3.14.
echo Instale Python 3.12 ou 3.13 SOMENTE se nao houver uma versao compativel.
echo Execute DIAGNOSTICO_WINDOWS.bat e envie a tela se o erro continuar.
pause
exit /b 1

:env_ready
echo [1/4] Python isolado do Hub:
".venv\Scripts\python.exe" --version
if errorlevel 1 (
    echo [ERRO] Ambiente virtual nao esta funcional.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -c "import sys; assert (3,11) <= sys.version_info[:2] <= (3,14), 'Versao nao homologada'"
if errorlevel 1 (
    echo [ERRO] O Python do ambiente nao esta entre 3.11 e 3.14.
    pause
    exit /b 1
)
echo.
echo [2/4] Conferindo dependencias...
".venv\Scripts\python.exe" -u verificar_dependencias.py
if errorlevel 1 (
    echo.
    echo [ERRO] Falha na verificacao ou instalacao de dependencias.
    echo Consulte instalacao_diagnostico.log e envie as ultimas linhas.
    pause
    exit /b 1
)
echo.
echo [3/4] Workspace local HTML/JavaScript pronto - sem exigir CDN/React na inicializacao.
echo.
echo [4/4] Iniciando API local e aguardando navegador...
".venv\Scripts\python.exe" -u start.py
echo.
echo Servidor encerrado. Se houver erro, copie a mensagem acima.
pause
exit /b 0

:try_venv
echo [INFO] Tentando criar ambiente com: %*
%* -m venv ".venv"
if errorlevel 1 (
    echo [AVISO] Nao foi possivel usar: %*
    if exist ".venv" rmdir /s /q ".venv"
    exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
    echo [AVISO] O interpretador nao foi criado por: %*
    if exist ".venv" rmdir /s /q ".venv"
    exit /b 1
)
".venv\Scripts\python.exe" -c "import sys, venv; assert (3,11) <= sys.version_info[:2] <= (3,14)"
if errorlevel 1 (
    echo [AVISO] Ambiente criado com interpretador incompativel.
    if exist ".venv" rmdir /s /q ".venv"
    exit /b 1
)
echo [OK] Ambiente criado com %*
exit /b 0
