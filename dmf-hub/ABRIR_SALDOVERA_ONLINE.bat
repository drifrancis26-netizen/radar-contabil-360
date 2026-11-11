@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"
title Saldovera online (equipe)
rem mesma pasta de dados do ABRIR_SALDOVERA.bat: a equipe ve as mesmas empresas deste computador
if not defined DMF_DATA_DIR if exist "Saldovera_backup.zip" set "DMF_DATA_DIR=%LOCALAPPDATA%\Saldovera"
if not defined DMF_DATA_DIR if exist "DMF_backup.zip" set "DMF_DATA_DIR=%LOCALAPPDATA%\Saldovera"
if not defined DMF_DATA_DIR if exist "%LOCALAPPDATA%\DMF_Contabil_Hub_Avaliacao\arquivos.db" set "DMF_DATA_DIR=%LOCALAPPDATA%\DMF_Contabil_Hub_Avaliacao"
if not defined DMF_DATA_DIR set "DMF_DATA_DIR=%LOCALAPPDATA%\Saldovera"
echo ==========================================================
echo              SALDOVERA ONLINE - ACESSO DA EQUIPE
echo ==========================================================
echo Programa: %CD%
echo Dados:    %DMF_DATA_DIR%
echo Endereco: https://app.saldovera.com.br
echo.
rem v3.0.72.6: dentro do OneDrive a sincronizacao do .venv deixa tudo lento para a equipe
echo "%CD%" | findstr /I "OneDrive" >nul && (
    echo [ATENCAO] O Saldovera esta dentro do OneDrive. A sincronizacao deixa o sistema LENTO para a equipe.
    echo           Instale em C:\Saldovera: extraia o zip la uma vez e abra por aquela pasta.
    echo.
)
if not exist "server.py" (
    echo [ERRO] Extraia TODO o ZIP em uma pasta antes de abrir.
    pause
    exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
    echo [ATENCAO] Abra primeiro o ABRIR_SALDOVERA.bat desta pasta uma vez, para instalar o Saldovera.
    echo Depois feche aquela janela e abra este arquivo de novo.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -u verificar_dependencias.py
if errorlevel 1 (
    echo [ERRO] Falha ao conferir as bibliotecas. Verifique a internet e tente de novo.
    pause
    exit /b 1
)
echo O vigia mantem o Saldovera no ar e aplica atualizacoes sozinho: basta colocar o
echo Saldovera_ATUAL.zip na pasta "atualizacao" desta instalacao. NAO feche esta janela.
echo.
:vigia
".venv\Scripts\python.exe" -u vigia_saldovera.py
rem v3.0.74.1: codigo 99 = o vigia foi atualizado e pediu para ser aberto de novo
if errorlevel 99 if not errorlevel 100 goto vigia
echo.
echo Saldovera online encerrado: a equipe nao consegue mais entrar ate voce abrir este arquivo de novo.
pause
exit /b 0
