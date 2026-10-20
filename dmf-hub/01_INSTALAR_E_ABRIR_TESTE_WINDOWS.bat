@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"
set "DMF_DATA_DIR=%LOCALAPPDATA%\DMF_Contabil_Hub_TESTE_GITHUB_20261020"
title DMF Hub - Testar fluxo linear v1.0.7
cls
echo ===========================================================
echo  DMF CONTABIL HUB v1.0.7 - CONTINUAR TESTES ANTERIORES
echo ===========================================================
echo.
echo Base usada no instalador anterior: %DMF_DATA_DIR%
echo Feche o Hub antigo antes de prosseguir.
echo.
call "%~dp0BACKUP_BASE_TESTE_WINDOWS.bat"
if errorlevel 1 (
  echo [ERRO] Backup preventivo falhou. Inicializacao interrompida.
  pause
  exit /b 1
)
call "%~dp0iniciar_windows.bat"
exit /b %ERRORLEVEL%
