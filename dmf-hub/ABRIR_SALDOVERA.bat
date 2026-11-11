@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"
title Saldovera
rem quem ja usava a versao anterior continua com os mesmos dados
rem com um backup junto, usa a pasta nova do Saldovera (a pasta antiga, se existir, fica intacta)
if not defined DMF_DATA_DIR if exist "Saldovera_backup.zip" set "DMF_DATA_DIR=%LOCALAPPDATA%\Saldovera"
if not defined DMF_DATA_DIR if exist "DMF_backup.zip" set "DMF_DATA_DIR=%LOCALAPPDATA%\Saldovera"
if not defined DMF_DATA_DIR if exist "%LOCALAPPDATA%\DMF_Contabil_Hub_Avaliacao\arquivos.db" set "DMF_DATA_DIR=%LOCALAPPDATA%\DMF_Contabil_Hub_Avaliacao"
if not defined DMF_DATA_DIR set "DMF_DATA_DIR=%LOCALAPPDATA%\Saldovera"
echo ==========================================================
echo                        SALDOVERA
echo ==========================================================
echo Programa: %CD%
echo Dados:    %DMF_DATA_DIR%
echo.
rem v3.0.72.6: dentro do OneDrive a sincronizacao do .venv deixa tudo lento para a equipe
echo "%CD%" | findstr /I "OneDrive" >nul && (
    echo [ATENCAO] O Saldovera esta dentro do OneDrive. A sincronizacao deixa o sistema LENTO para a equipe.
    echo           Instale em C:\Saldovera: extraia o zip la uma vez e abra por aquela pasta.
    echo.
)
if not exist "server.py" (
    echo [ERRO] Extraia TODO o ZIP em uma pasta antes de abrir.
    echo Clique com o botao direito no ZIP e escolha "Extrair tudo".
    pause
    exit /b 1
)

rem ---------- 1. Python ----------
if exist ".venv\Scripts\python.exe" goto :venv_ok
if exist ".venv" rmdir /s /q ".venv"
set "PY="
for %%V in (3.13 3.12 3.11 3.14) do (
    if not defined PY (
        py -%%V -c "import sys" >nul 2>nul && set "PY=py -%%V"
    )
)
if not defined PY (
    python -c "import sys; assert (3,11) <= sys.version_info[:2] <= (3,14)" >nul 2>nul && set "PY=python"
)
if not defined PY (
    for %%D in (Python314 Python313 Python312 Python311) do (
        if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\%%D\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\%%D\python.exe"
    )
)
if not defined PY (
    echo [1/3] Python nao encontrado. Instalando o Python 3.12 para este usuario...
    echo       Pode aparecer uma janela pedindo confirmacao: aceite.
    winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
    if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
)
if not defined PY (
    echo.
    echo [ERRO] Nao foi possivel instalar o Python automaticamente.
    echo Instale o Python 3.12 pelo site python.org, marcando "Add python.exe to PATH",
    echo e depois abra este arquivo de novo.
    start "" "https://www.python.org/downloads/windows/"
    pause
    exit /b 1
)
echo [1/3] Preparando o ambiente do Saldovera com %PY% ...
if "%PY:~0,3%"=="py " (%PY% -m venv ".venv") else ("%PY%" -m venv ".venv")
if not exist ".venv\Scripts\python.exe" (
    echo [ERRO] Nao foi possivel criar o ambiente do Saldovera.
    pause
    exit /b 1
)
:venv_ok

rem ---------- 2. Bibliotecas (somente na primeira vez; precisa de internet) ----------
echo [2/3] Conferindo bibliotecas...
".venv\Scripts\python.exe" -u verificar_dependencias.py
if errorlevel 1 (
    echo.
    echo [ERRO] Falha ao instalar as bibliotecas. Verifique a internet e tente de novo.
    echo Se continuar, envie o arquivo instalacao_diagnostico.log desta pasta.
    pause
    exit /b 1
)

rem ---------- 3. Dados de exemplo enviados junto (opcional) ----------
set "BACKUP="
if exist "DMF_backup.zip" set "BACKUP=DMF_backup.zip"
if exist "Saldovera_backup.zip" set "BACKUP=Saldovera_backup.zip"
if defined BACKUP if not exist "%DMF_DATA_DIR%\arquivos.db" (
    echo [3/3] Carregando os dados do arquivo %BACKUP%...
    if not exist "%LOCALAPPDATA%" mkdir "%LOCALAPPDATA%"
    ".venv\Scripts\python.exe" backup_v1.py "%BACKUP%" --servidor-fechado
    if errorlevel 1 (
        echo [AVISO] Nao foi possivel carregar o backup. O Saldovera abre vazio.
    )
)

echo [3/3] Abrindo o Saldovera no navegador. Mantenha esta janela aberta enquanto usa.
echo.
".venv\Scripts\python.exe" -u start.py
echo.
echo Saldovera encerrado.
pause
exit /b 0
