@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"
set "DMF_DATA_DIR=%LOCALAPPDATA%\DMF_Contabil_Hub_TESTE_CONFRONTO_v1_0_7"
title DMF Hub - Base nova fluxo v1.0.7
echo.
echo Iniciando uma base NOVA, separada e persistente:
echo %DMF_DATA_DIR%
echo A base anterior nao sera alterada.
echo.
call "%~dp0iniciar_windows.bat"
exit /b %ERRORLEVEL%
